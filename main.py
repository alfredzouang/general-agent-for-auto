from agents.services.bing_services import BingService
from agents.services.weather_services import WeatherService
from langgraph.prebuilt import create_react_agent
from langchain_openai import AzureChatOpenAI
import os
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()  # Load environment variables from .env file

def test_agents():
    llm = AzureChatOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        api_version=os.environ["AZURE_OPENAI_API_VERSION"],
        azure_deployment="gpt-5-mini",
        model="gpt-5-mini",
    )

    weather_tool = WeatherService.get_weather_by_location
    weather_tool_by_coords = WeatherService.get_weather_by_coordinates
    search_tool = BingService.get_bing_search_agent_tool

    general_agent = create_react_agent(
        name="general_agent",
        model=llm,
        tools=[search_tool, weather_tool, weather_tool_by_coords],
    )

    # Test the general agent with a query
    current_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    query = f"What's the latest news about donald trump and h1b today? ** IMPORTANT** Current datetime is {current_date}?"
    input = {"messages": [{"role": "user", "content": query}]}
    response = general_agent.invoke(input)
    print("Response from general agent:")
    print(response["messages"][-1].content)

if __name__ == "__main__":
    test_agents()
