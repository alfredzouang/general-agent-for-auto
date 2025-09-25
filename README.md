# General Agent for Auto

一个基于 FastAPI + LangGraph 的通用智能代理服务，聚合天气、股票、新闻与必应搜索等工具，提供统一的 `/agents/invoke` 接口进行智能决策与信息检索。支持本地开发、Docker 运行、以及通过 Helm 在 Kubernetes 集群中部署。

提示：本文档不包含任何真实密钥，示例中的环境变量值均为占位符。请勿将真实密钥提交至版本库。

## 功能特性

- FastAPI 提供标准化 REST API 与内置文档（Swagger UI）
- LangGraph + LangChain 构建通用 Agent 流程编排
- 集成工具
  - WeatherService：按城市或经纬度查询天气
  - StockService：按股票代码查询行情（含中国/香港/美股）
  - NewsService：按关键词检索新闻
  - BingService：必应搜索代理工具
- CORS 可配置，默认允许所有来源（生产环境建议限制）
- 可本地运行（uvicorn）、Docker 打包、Helm 一键部署到 K8s（LoadBalancer 暴露服务）

## 目录结构

```
.
├── api.py                          # FastAPI 入口（app 定义与 CORS 配置，包含 /docs /openapi.json）
├── agents/
│   ├── routes/agent_routes.py      # /agents 路由：健康检查与 invoke
│   ├── graph/                      # LangGraph 图构建
│   │   ├── general_agent_graph.py
│   │   └── agent_state.py
│   ├── services/                   # 业务工具服务
│   │   ├── weather_services.py
│   │   ├── stock_services.py
│   │   ├── news_services.py
│   │   └── bing_services.py
│   ├── models/                     # Pydantic / 数据模型
│   │   ├── agent_models.py         # AgentRequestModel / AgentResponseModel / ContextSchema
│   │   ├── weather_models.py
│   │   ├── stock_models.py
│   │   └── news_models.py
│   └── utils/                      # 股票/新闻等工具函数
├── Dockerfile
├── helm/general-agent/             # Helm Chart（K8s 部署）
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
├── scripts/build_deploy.sh         # 构建并部署到 K8s（分离 .env 为 ConfigMap/Secret）
├── requirements.txt
├── pyproject.toml
└── README.md
```

## 运行环境与依赖

- Python 3.12+
- 主要依赖（节选，详见 `pyproject.toml` / `requirements.txt`）
  - fastapi, uvicorn
  - langgraph, langchain, langchain-openai
  - openai, azure-identity, azure-ai-projects
  - numpy, pandas, yfinance, akshare
  - python-dotenv 等

## 环境变量（.env）

在项目根目录创建 `.env` 文件，示例（请替换为你自己的值）：

```
# CORS
ALLOWED_ORIGINS=*

# 应用端口（本地/容器）
PORT=8000

# Azure OpenAI / OpenAI（按实际使用的提供商配置）
AZURE_OPENAI_API_KEY=your_azure_key
AZURE_OPENAI_ENDPOINT=https://your-azure-openai-endpoint/
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-5-mini
AZURE_OPENAI_MODEL_NAME=gpt-5-mini
AZURE_OPENAI_API_VERSION=2024-12-01-preview

# 可选：AI Foundry / Bing 相关（如果你的工具中使用到）
AI_FOUNDRY_PROJECT_ENDPOINT=...
AI_FOUNDRY_PROJECT_KEY=...
AI_FOUNDRY_BING_CONNECTION_NAME=...
AI_FOUNDRY_AGENT_ID=...
MODEL_DEPLOYMENT_NAME=...
```

注意：
- 真实密钥请仅保存在 `.env` 或安全的 Secret 管理中，切勿提交到 Git。
- 跨域来源在生产环境请设置为具体域名列表，例如 `ALLOWED_ORIGINS=https://example.com,https://admin.example.com`。

## 本地开发与运行

1) 安装依赖
```
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

2) 准备 `.env`（参考上文）

3) 启动服务（两种方式二选一）
- 直接运行入口（带 reload）
```
python api.py
```
- 或使用 uvicorn（推荐，热重载）
```
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

4) 访问
- 根接口：`http://localhost:8000/`
- 文档页：`http://localhost:8000/docs`
- 健康检查：`http://localhost:8000/agents/health`

## API 说明

服务入口在 `api.py`，路由在 `agents/routes/agent_routes.py`。

- GET `/`  
  返回服务名称与版本

- GET `/agents/health`  
  健康检查：`{"status": "ok"}`

- POST `/agents/invoke`  
  调用通用 Agent。请求与响应模型定义见 `agents/models/agent_models.py`：
  - 请求模型 `AgentRequestModel`：
    - `messages`: ChatMessage 列表（包含 `role` 与 `content`）
    - 可选：`latitude`、`longitude`、`current_date`
  - 响应模型 `AgentResponseModel`：
    - `messages`: Agent 输出的对话消息列表
    - `has_card`: 是否返回卡片
    - `card_type`: `news` / `stock` / `weather` 等
    - `news` / `stock` / `weather`: 对应的结构化列表

示例请求（JSON）：
```json
{
  "messages": [
    { "role": "user", "content": "帮我查询今天上海的天气，并且看看特斯拉的最新股价与相关新闻" }
  ],
  "latitude": 31.2304,
  "longitude": 121.4737,
  "current_date": "2025-09-25"
}
```

示例 curl：
```
curl -X POST http://localhost:8000/agents/invoke \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role":"user","content":"查询 AAPL 最新股价"}],
    "current_date":"2025-09-25"
  }'
```

注意：
- `messages` 使用标准角色：`user`/`assistant`/`system`，最常见用法仅需提供 `user` 输入。
- 服务会在内部将来回消息转换为 LangGraph 的 `MessagesState`，并调用已注册的工具进行决策与信息检索。

## Docker 运行

构建镜像（本地）：
```
docker build -t general-agent:local .
```

运行容器（加载 .env）：
```
docker run --env-file .env -p 8000:8000 general-agent:local
```

镜像内默认命令：
```
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
```

## Kubernetes 部署（Helm）

项目内置 Helm Chart：`helm/general-agent/`，默认通过 `LoadBalancer` 暴露服务。

关键值（`helm/general-agent/values.yaml`）：
- `image.repository`: `tradingaz.azurecr.io/general-agent`
- `image.tag`: `latest`（建议在生产中使用固定版本标签）
- `service.type`: `LoadBalancer`
- `service.port`: `80`（映射到容器 `targetPort: 8000`）
- `configMapName`: `general-agent-config`
- `secretName`: `general-agent-secret`

### 一键构建与部署脚本

`scripts/build_deploy.sh [IMAGE_TAG] [NAMESPACE]`

- 功能：
  - 使用 `docker buildx` 构建 `linux/amd64` 镜像并推送到 ACR
  - 将 `.env` 按键名自动拆分为 ConfigMap（非敏感）与 Secret（敏感），并应用到 K8s
  - `helm upgrade --install` 安装/更新 Chart
  - 等待 Deployment rollout 完成，并输出 Service 信息

- 依赖：
  - Docker（支持 buildx）
  - kubectl / helm
  - Azure CLI（可选，用于 `az acr login`）
  - 已配置对 `tradingaz.azurecr.io` 的拉取权限

- 示例：
```
# 使用默认 latest 标签与 general-agent 命名空间
scripts/build_deploy.sh

# 指定标签与命名空间
scripts/build_deploy.sh v0.1.0 production
```

部署后，获取外网访问地址：
```
kubectl get svc general-agent -n <namespace>
# 然后访问：
# http://<EXTERNAL_IP>:80/
# http://<EXTERNAL_IP>:80/docs
```

## 安全与合规

- 严禁将真实密钥提交到 Git；请使用 `.env`（本地）或 K8s Secret（集群）进行管理。
- CORS 在生产环境建议设置为受控域名；避免 `ALLOWED_ORIGINS=*`。
- Helm 部署中 Secret/ConfigMap 根据 `.env` 键名自动分类（包含 KEY/SECRET/PASSWORD/TOKEN/API_KEY/ACCESS_KEY/CONNECTION_STRING 等字样视为密钥）。

## 开发建议

- 修改/新增工具服务时，确保在 `agents/routes/agent_routes.py` 的 `get_general_agent()` 中将工具函数添加到 `tools` 列表，并在 `GraphSetup` 中正确编排。
- 若需要模型或部署名变更，请更新以下环境变量：
  - `AZURE_OPENAI_ENDPOINT`
  - `AZURE_OPENAI_API_KEY`
  - `AZURE_OPENAI_API_VERSION`
  - `AZURE_OPENAI_DEPLOYMENT_NAME`
  - `AZURE_OPENAI_MODEL_NAME`
- 本地调试建议使用 `uvicorn api:app --reload` 开启热重载。

## 许可证

当前仓库未显式声明许可证。如需开源发布，请添加合适的 LICENSE 文件（例如 MIT）。
