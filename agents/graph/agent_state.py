from typing import Annotated, Sequence, Optional, List
from pydantic import Field
from langgraph.graph import MessagesState
from agents.models.weather_models import WeatherInfo
from agents.models.news_models import NewsArticle
from agents.models.stock_models import StockInfo

class AgentState(MessagesState):

    history: Annotated[
        Optional[Sequence[str]],
        Field(
            description="The history of the conversation, including user and assistant messages.",
            example=[
                "User: Hello, how are you?",
                "Assistant: I'm good, thank you! How can I assist you today?",
                "User: Can you tell me a joke?",
                "Assistant: Sure! Why did the scarecrow win an award? Because he was outstanding in his field!"
            ]
        )
    ] = None

    has_card: Annotated[
        Optional[bool],
        Field(description="Indicates if a card is returned.")
    ] = False

    card_type: Annotated[
        Optional[str],
        Field(description="The type of card returned, e.g., 'news', 'stock', 'weather'.")
    ] = None

    weather: Annotated[
        Optional[List[WeatherInfo]],
        Field(description="A list of weather information objects.")
    ] = None

    news: Annotated[
        Optional[List[NewsArticle]],
        Field(description="A list of news article objects.")
    ] = None

    stock: Annotated[
        Optional[List[StockInfo]],
        Field(description="A list of stock information objects.")
    ] = None
