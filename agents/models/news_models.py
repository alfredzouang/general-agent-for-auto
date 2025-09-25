from typing import Optional, Dict, Any, Annotated, List, Union
from pydantic import BaseModel, Field

class NewsArticle(BaseModel):
    title: str = Field(..., description="The title of the news article.")
    url: str = Field(..., description="The URL of the news article.")
    summary: Optional[str] = Field(None, description="A brief summary of the news article.")
    source: Optional[str] = Field(None, description="The source or publisher of the news article.")
    published_at: Optional[str] = Field(None, description="The publication date and time of the news article in ISO 8601 format.")