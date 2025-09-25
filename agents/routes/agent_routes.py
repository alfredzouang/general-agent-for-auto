from fastapi import APIRouter, HTTPException
from agents.models.agent_models import AgentRequestModel, AgentResponseModel, ContextSchema
from langchain_openai import AzureChatOpenAI
from agents.graph.general_agent_graph import GraphSetup
from agents.services.bing_services import BingService
from agents.services.weather_services import WeatherService
from agents.services.stock_services import StockService
from agents.services.news_services import NewsService
import os
import json
from dotenv import load_dotenv
from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    ChatMessage,
    BaseMessage,
)
from typing import List

load_dotenv()

router = APIRouter(prefix="/agents", tags=["agents"])

_general_agent = None


def _ensure_env(var: str) -> str:
    val = os.environ.get(var)
    if not val:
        raise RuntimeError(f"Missing required environment variable: {var}")
    return val


def get_general_agent():
    global _general_agent
    if _general_agent is not None:
        return _general_agent

    endpoint = _ensure_env("AZURE_OPENAI_ENDPOINT")
    api_key = _ensure_env("AZURE_OPENAI_API_KEY")
    api_version = _ensure_env("AZURE_OPENAI_API_VERSION")
    deployment_name = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-5-mini")
    model_name = os.environ.get("AZURE_OPENAI_MODEL_NAME", "gpt-5-mini")

    llm = AzureChatOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=api_version,
        azure_deployment=deployment_name,
        model=model_name,
    )

    tools = [
        WeatherService.get_weather_by_location,
        WeatherService.get_weather_by_coordinates,
        StockService.get_stock_by_symbol,
        NewsService.get_news_by_query,
        BingService.get_bing_search_agent_tool,
    ]

    graph = GraphSetup(llm=llm, tools=tools).setup_graph()
    _general_agent = graph
    return _general_agent


def _to_chat_message(m: BaseMessage) -> ChatMessage:
    if isinstance(m, ChatMessage):
        return m
    if isinstance(m, HumanMessage):
        role = "user"
    elif isinstance(m, AIMessage):
        role = "assistant"
    elif isinstance(m, SystemMessage):
        role = "system"
    elif isinstance(m, ToolMessage):
        role = "tool"
    else:
        role = getattr(m, "type", "assistant")
    return ChatMessage(
        role=role,
        content=m.content,
        additional_kwargs=getattr(m, "additional_kwargs", {}),
        response_metadata=getattr(m, "response_metadata", {}),
        name=getattr(m, "name", None),
        id=getattr(m, "id", None),
    )


@router.get("/health")
def health():
    return {"status": "ok"}


def _normalize_input_messages(messages: List[ChatMessage]) -> List[BaseMessage]:
    normalized: List[BaseMessage] = []
    for m in messages:
        if isinstance(m, BaseMessage):
            normalized.append(m)
        else:
            # Pydantic ChatMessage from request is already a ChatMessage with role/content fields
            role = getattr(m, "role", "user")
            content = getattr(m, "content", "")
            name = getattr(m, "name", None)
            normalized.append(ChatMessage(role=role, content=content, name=name))
    return normalized


@router.post("/invoke", response_model=AgentResponseModel)
def invoke_agent(request: AgentRequestModel):
    try:
        agent = get_general_agent()

        # Convert incoming messages to BaseMessage list for MessagesState
        messages_input = _normalize_input_messages(request.messages)
        input_data = {"messages": messages_input}

        # Build context and pass via config per latest LangGraph pattern
        context_obj = ContextSchema(
            latitude=request.latitude,
            longitude=request.longitude,
            current_date=request.current_date,
            user_name=(
                request.messages[0].name
                if request.messages and getattr(request.messages[0], "name", None)
                else None
            ),
        )
        # Invoke compiled graph with proper runtime context per latest LangGraph
        result = agent.invoke(input_data, context=context_obj)

        # Extract messages
        out_messages = result.get("messages", [])
        print(f"Agent returned: {result}")
        normalized = []
        for m in out_messages:
            if isinstance(m, BaseMessage):
                normalized.append(_to_chat_message(m))
            else:
                # Fallback: stringify unknown structures
                normalized.append(ChatMessage(role="assistant", content=json.dumps(m, ensure_ascii=False)))

        # Extract structured fields if present
        has_card = bool(result.get("has_card", False))
        card_type = result.get("card_type", None)
        weather_list = result.get("weather", None)
        news_list = result.get("news", None)
        stock_list = result.get("stock", None)

        return AgentResponseModel(
            messages=normalized,
            has_card=has_card,
            card_type=card_type,
            weather=weather_list,
            news=news_list,
            stock=stock_list,
        )

    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent invocation failed: {e}")
