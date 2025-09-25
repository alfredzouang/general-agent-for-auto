from typing import Optional, Dict, Any, Annotated, List, Union
from pydantic import BaseModel, Field

class StockInfo(BaseModel):
    symbol: str = Field(..., description="The stock ticker symbol, e.g., AAPL for Apple Inc.")
    company_name: Optional[str] = Field(None, description="The full name of the company.")
    current_price: Optional[float] = Field(None, description="The current trading price of the stock.")
    change_percent: Optional[float] = Field(None, description="The percentage change in stock price from the previous close.")
    day_high: Optional[float] = Field(None, description="The highest price of the stock during the current trading session.")
    trade_date: Optional[str] = Field(None, description="The date of the current trading session.")
    day_low: Optional[float] = Field(None, description="The lowest price of the stock during the current trading session.")
    open_price: Optional[float] = Field(None, description="The price of the stock at market open.")
    close_price: Optional[float] = Field(None, description="The price of the stock at market close.")
    volume: Optional[int] = Field(None, description="The number of shares traded during the current trading session.")
    currency: Optional[str] = Field(None, description="The currency in which the stock is traded, e.g., USD.")
    market_cap: Optional[float] = Field(None, description="The total market capitalization of the company.")
    industry: Optional[str] = Field(None, description="The industry sector of the company.")
    sector: Optional[str] = Field(None, description="The broader sector category of the company.")
    exchange: Optional[str] = Field(None, description="The stock exchange where the stock is listed, e.g., NASDAQ.")
                                      