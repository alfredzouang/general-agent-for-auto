import os
from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from azure.ai.agents.models import BingGroundingTool
from langchain_core.tools import tool, InjectedToolCallId
from agents.models import NewsArticle
from azure.ai.agents.models import ResponseFormatJsonSchema, AgentsResponseFormat
from dotenv import load_dotenv
import re
import json
from urllib.parse import urlparse
load_dotenv()  # Load environment variables from .env file
# Create an Azure AI Client from an endpoint, copied from your Azure AI Foundry project.
# You need to login to Azure subscription via Azure CLI and set the environment variables
project_endpoint = os.environ.get("AI_FOUNDRY_PROJECT_ENDPOINT")  # Ensure the PROJECT_ENDPOINT environment variable is set

# Create an AIProjectClient instance

class BingService:

    @staticmethod
    @tool(name_or_callable="get_search_results", description="Use this tool to search the web for relevant information/news/wiki/etc to answer user queries.")
    def get_bing_search_agent_tool(query: str):
        
        project_client = AIProjectClient(
            endpoint=project_endpoint,
            credential=DefaultAzureCredential()  # Use Azure Default Credential for authentication
        )
        agent_id = os.environ.get("AI_FOUNDRY_AGENT_ID")

        with project_client:
            agent = project_client.agents.get_agent(agent_id)
            thread = project_client.agents.threads.create()
            message = project_client.agents.messages.create(
                thread_id=thread.id,
                role="user",  # Role of the message sender
                content=query,  # Message content
            )
            # response_format = AgentsResponseFormat(type="json_object")
            run = project_client.agents.runs.create_and_process(
                thread_id=thread.id,
                agent_id=agent.id,
                # tool_choice={"type": "bing_grounding"},
            )
            while run.status in ("queued", "in_progress"):
                run = project_client.agents.runs.get(thread_id=thread.id, run_id=run.id)
                print(f"Run status: {run.status}")

            print(f"Run finished with status: {run.status}")

            # Check if the run failed
            if run.status == "failed":
                print(f"Run failed: {run.last_error}")
                return "Error: The agent run failed."

            # Fetch and return the last assistant message (not the user's echo)
            messages_iter = project_client.agents.messages.list(thread_id=thread.id)
            messages_list = list(messages_iter)
            if not messages_list:
                return "No messages returned from agent."
            assistant_messages = [m for m in messages_list if getattr(m, "role", None) == "assistant"]
            last_message = assistant_messages[-1] if assistant_messages else messages_list[-1]
            # Build structured payload for news
            content = getattr(last_message, "content", str(last_message))

            summary_text = ""
            articles = []
            try:
                if isinstance(content, str):
                    summary_text = content
                    # Extract URLs from the text
                    urls = set(re.findall(r"https?://\\S+", summary_text))
                    for u in urls:
                        clean_u = u.rstrip(".,);]\"'")
                        src = urlparse(clean_u).netloc or None
                        articles.append({
                            "title": src or "Link",
                            "url": clean_u,
                            "summary": None,
                            "source": src,
                            "published_at": None
                        })
                else:
                    # content may be list of blocks with text + annotations
                    blocks = content if isinstance(content, (list, tuple)) else [content]
                    texts = []
                    urls = set()
                    for b in blocks:
                        # Try to access as object or dict
                        txt = getattr(b, "text", None) or (b.get("text") if isinstance(b, dict) else None) or str(b)
                        if txt:
                            texts.append(str(txt))
                            for u in re.findall(r"https?://\\S+", str(txt)):
                                urls.add(u.rstrip(".,);]\"'"))
                        anns = getattr(b, "annotations", None) or (b.get("annotations") if isinstance(b, dict) else None)
                        if isinstance(anns, (list, tuple)):
                            for a in anns:
                                url = getattr(a, "url", None) or (a.get("url") if isinstance(a, dict) else None)
                                title = getattr(a, "title", None) or (a.get("title") if isinstance(a, dict) else None)
                                if url:
                                    urls.add(url)
                                    src = urlparse(url).netloc or None
                                    articles.append({
                                        "title": title or (src or "Link"),
                                        "url": url,
                                        "summary": None,
                                        "source": src,
                                        "published_at": None
                                    })
                    summary_text = "\\n".join(texts) if texts else str(content)
                    existing_urls = {a["url"] for a in articles}
                    for u in urls:
                        if u not in existing_urls:
                            src = urlparse(u).netloc or None
                            articles.append({
                                "title": src or "Link",
                                "url": u,
                                "summary": None,
                                "source": src,
                                "published_at": None
                            })
            except Exception:
                summary_text = str(content)

            payload = {
                "type": "news_result",
                "message": summary_text,
                "news": articles
            }
            return json.dumps(payload, ensure_ascii=False)

# === Simple smoke test ===
def _check_env():
    base_required = ["AI_FOUNDRY_PROJECT_ENDPOINT", "AI_FOUNDRY_BING_CONNECTION_NAME"]
    missing = [k for k in base_required if not os.environ.get(k)]
    has_agent = bool(os.environ.get("AI_FOUNDRY_AGENT_ID"))
    has_model = bool(os.environ.get("MODEL_DEPLOYMENT_NAME"))
    if not (has_agent or has_model):
        missing.append("MODEL_DEPLOYMENT_NAME or AI_FOUNDRY_AGENT_ID")
    return (len(missing) == 0, missing)

def _smoke_test(query: str = "What’s the latest news about Microsoft?"):
    import time
    import traceback

    print("[BingService Smoke Test] Starting...")
    ok, missing = _check_env()
    if not ok:
        print("[BingService Smoke Test] Missing required environment variables:")
        for k in missing:
            print(f"  - {k}")
        print("Set these in your .env and retry.")
        return

    try:
        start = time.time()
        result = BingService.get_bing_search_agent_tool(query)
        elapsed = time.time() - start
        print(f"[BingService Smoke Test] Call completed in {elapsed:.2f}s")
        # Pretty print the full result without truncation
        print("[BingService Smoke Test] Full result:")
        try:
            import json
            from pprint import pformat

            def _json_dump(obj):
                return json.dumps(
                    obj,
                    indent=2,
                    ensure_ascii=False,
                    default=lambda o: getattr(o, "__dict__", str(o)),
                )

            if isinstance(result, str):
                # Try to parse as JSON string
                try:
                    parsed = json.loads(result)
                    print(_json_dump(parsed))
                except Exception:
                    # Not JSON, print raw string
                    print(result)
            elif isinstance(result, (dict, list, tuple, set)):
                # Collections: json dump if possible, else pprint
                try:
                    print(_json_dump(result))
                except Exception:
                    print(pformat(result, width=100, compact=False))
            else:
                # Attempt to serialize object via __dict__, else repr/pprint
                to_dump = getattr(result, "__dict__", result)
                try:
                    print(_json_dump(to_dump))
                except Exception:
                    try:
                        print(pformat(to_dump, width=100, compact=False))
                    except Exception:
                        print(str(to_dump))
        except Exception:
            print("[BingService Smoke Test] Result obtained but pretty printing failed; printing raw:")
            print(result)
    except Exception as e:
        print("[BingService Smoke Test] Exception occurred during call:")
        print(f"Type: {type(e).__name__}, Message: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    import sys
    query = " ".join(sys.argv[1:]).strip() or "What’s the latest news about Microsoft?"
    _smoke_test(query)
