from typing import Any, List
from langchain_openai import AzureChatOpenAI
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime
from agents.graph.agent_state import AgentState
from agents.models.agent_models import ContextSchema, AgentResponseModel
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import PydanticOutputParser, SimpleJsonOutputParser
import json
from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

class GraphSetup:
    """
    Builds a LangGraph StateGraph for a general agent using:
      - an LLM bound to provided tools for tool-calling
      - a ToolNode to execute tools
      - a simple respond node to terminate when no further tool calls are needed
    """

    def __init__(self, llm: AzureChatOpenAI, tools: List[Any]):
        self.llm = llm
        self.tools = tools

    def setup_graph(self) -> Any:
        # Bind tools to model for function/tool calling
        model_with_tools = self.llm.bind_tools(self.tools)
        # Define the function that calls the model
        def call_model(state: AgentState, runtime: Runtime[ContextSchema]):
            # Prompt expects a list of messages; we pass system + context (if any) + prior messages
            prompt_template = ChatPromptTemplate.from_messages(
                [
                    ("system", "You are a helpful assistant. Answer the user queries. Answer in user's language."),
                    MessagesPlaceholder(variable_name="messages"),
                ]
            )
            chain = prompt_template | model_with_tools

            messages_for_prompt = []
            if runtime and getattr(runtime, "context", None):
                try:
                    context_text = runtime.context.json()
                except Exception:
                    context_text = str(runtime.context)
                # Local import to avoid changing top-level imports
                from langchain_core.messages import SystemMessage
                messages_for_prompt.append(SystemMessage(content=f"Additional context: {context_text}"))

            # Append conversation messages from state
            messages_for_prompt.extend(state["messages"])

            # Invoke the chain; returns an AIMessage (possibly with tool_calls)
            response = chain.invoke({"messages": messages_for_prompt})

            # Append the model response to the message list for MessagesState reducer
            return {"messages": [response]}

        # Define the function that determines whether to continue or not
        def should_continue(state: AgentState):
            messages = state["messages"]
            last_message = messages[-1]
            # If there is no function call, then we respond (end)
            if not getattr(last_message, "tool_calls", None):
                return "respond"
            # Otherwise if there is, we continue to tools
            else:
                return "continue"

        # Define the function that responds/terminates
        # Parse structured tool outputs (weather_result, news_result, stock_result)
        # and populate fields in state for the API to return.
        def respond(state: AgentState):
            messages = state["messages"]

            latest_text: str | None = None
            found_types = set()
            weather_items = None
            news_items = None
            stock_items = None

            # Walk backwards to find the latest structured tool outputs
            for m in reversed(messages):
                try:
                    content = getattr(m, "content", None)
                    if isinstance(content, str) and content.strip().startswith("{"):
                        obj = json.loads(content)
                        if isinstance(obj, dict):
                            t = obj.get("type")
                            if t == "weather_result":
                                weather_items = obj.get("weather", None)
                                found_types.add("weather")
                                if not latest_text and obj.get("message"):
                                    latest_text = obj.get("message")
                            elif t == "news_result":
                                news_items = obj.get("news", None)
                                found_types.add("news")
                                if not latest_text and obj.get("message"):
                                    latest_text = obj.get("message")
                            elif t == "stock_result":
                                stock_items = obj.get("stock", None)
                                found_types.add("stock")
                                if not latest_text and obj.get("message"):
                                    latest_text = obj.get("message")
                except Exception:
                    continue

            updates: dict = {}
            if found_types:
                updates["has_card"] = True
                # If multiple types found, mark as multi; else single type
                updates["card_type"] = "multi" if len(found_types) > 1 else next(iter(found_types))
                if weather_items is not None:
                    updates["weather"] = weather_items
                if news_items is not None:
                    updates["news"] = news_items
                if stock_items is not None:
                    updates["stock"] = stock_items
                # Ensure a clear final assistant message is appended
                if latest_text:
                    updates["messages"] = [AIMessage(content=latest_text)]
            # If no structured payload found, just end without changes
            return updates

        # Define a new graph
        workflow = StateGraph(AgentState, context_schema=ContextSchema)

        # Define the nodes we will cycle between
        workflow.add_node("agent", call_model)
        workflow.add_node("respond", respond)
        workflow.add_node("tools", ToolNode(self.tools))

        # Set the entrypoint as `agent`
        workflow.set_entry_point("agent")

        # Add conditional edges
        workflow.add_conditional_edges(
            "agent",
            should_continue,
            {
                "continue": "tools",
                "respond": "respond",
            },
        )

        # Tool execution returns to the agent; respond terminates
        workflow.add_edge("tools", "agent")
        workflow.add_edge("respond", END)

        # Compile and return the runnable app
        return workflow.compile()
