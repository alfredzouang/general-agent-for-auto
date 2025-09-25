from pydantic import BaseModel
from typing import Optional
from enum import Enum
from .news_models import NewsArticle
from .weather_models import WeatherInfo
from .stock_models import StockInfo

class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class ChatMessage(BaseModel):
    role: Role
    content: str