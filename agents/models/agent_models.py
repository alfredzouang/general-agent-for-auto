from typing import Optional, Dict, Any, Annotated, List, Union
from pydantic import BaseModel, Field
from agents.models.news_models import NewsArticle
from agents.models.stock_models import StockInfo
from agents.models.weather_models import WeatherInfo
from langgraph.graph import MessagesState
from langchain_core.messages.chat import ChatMessage, ChatMessageChunk

class ContextSchema(BaseModel):
    latitude: Optional[float] = Field(None, description="The latitude coordinate for weather queries.")
    longitude: Optional[float] = Field(None, description="The longitude coordinate for weather queries.")
    current_date: Optional[str] = Field(None, description="The current date in YYYY-MM-DD format, useful for date-specific queries.")
    user_name: Optional[str] = Field(None, description="The name of the user interacting with the agent.")

class AgentRequestModel(BaseModel):
    messages: Annotated[
        List[ChatMessage],
        Field(description="A list of chat messages exchanged during the agent's operation.")
    ]

    latitude: Optional[float] = Field(None, description="The latitude coordinate for weather queries.")
    longitude: Optional[float] = Field(None, description="The longitude coordinate for weather queries.")
    current_date: Optional[str] = Field(None, description="The current date in YYYY-MM-DD format, useful for date-specific queries.")

class AgentResponseModel(BaseModel):

    messages: Annotated[
        List[Union[ChatMessage, ChatMessageChunk]],
        Field(description="A list of chat messages exchanged during the agent's operation.")
    ]
    has_card: Optional[bool] = Field(False, description="Indicates if a card is returned.")
    card_type: Optional[str] = Field(None, description="The type of card returned, e.g., 'news', 'stock', 'weather'.")

    news: Optional[Annotated[
        List[NewsArticle],
        Field(description="A list of news article objects.")
    ]] = None
    stock: Optional[Annotated[
        List[StockInfo],
        Field(description="A list of stock information objects.")
    ]] = None
    weather: Optional[Annotated[
        List[WeatherInfo],
        Field(description="A list of weather information objects.")
    ]] = None
