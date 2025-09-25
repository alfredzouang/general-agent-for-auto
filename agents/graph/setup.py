from typing import Dict, Any, Annotated
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph, START
from langgraph.prebuilt import ToolNode, create_react_agent,InjectedState
from langgraph.types import Command
from langchain_core.tools import tool, InjectedToolCallId
from langgraph.graph import MessagesState
from agents.services.bing_services import create_bing_tool
from agents.services.weather_services import WeatherService

def create_handoff_tool(*, agent_name: str, description: str | None = None):
    name = f"transfer_to_{agent_name}"
    description = description or f"Transfer to {agent_name}"

    @tool(name, description=description)
    def handoff_tool(
        state: Annotated[MessagesState, InjectedState], 
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> Command:
        tool_message = {
            "role": "tool",
            "content": f"Successfully transferred to {agent_name}",
            "name": name,
            "tool_call_id": tool_call_id,
        }
        return Command(  
            goto=agent_name,  
            update={"messages": state["messages"] + [tool_message]},  
            graph=Command.PARENT,  
        )
    return handoff_tool

def create_weather_agent(llm: ChatOpenAI):
    return create_react_agent(
        name="weather_agent",
        llm=llm,
        system_message="You are a helpful weather assistant. Use the tools to provide accurate weather information.",
        tools=[create_handoff_tool(agent_name="general_agent", description="Transfer to general agent for non-weather queries.")],
    )

def create_stock_agent(llm: ChatOpenAI):
    return create_react_agent(
        name="stock_agent",
        llm=llm,
        system_message="You are a helpful stock market assistant. Use the tools to provide accurate stock information.",
        tools=[create_handoff_tool(agent_name="general_agent", description="Transfer to general agent for non-stock queries.")],
    )

# 导入统一日志系统
from agents.logging.logging_init import get_logger
logger = get_logger("default")

class GraphSetup:

    def __init__(
            self,
            llm: ChatOpenAI,
            tool_nodes: Dict[str, ToolNode],
    ):
        self.llm = llm
        self.tool_nodes = tool_nodes

    def setup_graph(
            self
    ) -> StateGraph:
        pass

