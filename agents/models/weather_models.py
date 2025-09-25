from typing import Optional, Dict, Any, Annotated, List, Union
from pydantic import BaseModel, Field

class WeatherInfo(BaseModel):
    location: str = Field(..., description="The name of the location for which the weather information is provided.")
    temperature: Optional[float] = Field(None, description="The current temperature in Celsius.")
    humidity: Optional[float] = Field(None, description="The current humidity percentage.")
    condition: Optional[str] = Field(None, description="A brief description of the current weather condition, e.g., 'Sunny', 'Rainy'.")
    wind_direction: Optional[str] = Field(None, description="The direction of the wind, e.g., 'NW' for northwest.")
    maximum_wind_speed: Optional[float] = Field(None, description="The maximum wind speed in km/h.")
    forecast: Optional[List[Dict[str, Any]]] = Field(None, description="A list of dictionaries containing forecast information for the next few days. Each dictionary may include keys like 'day', 'high_temp', 'low_temp', and 'condition'.")
    weather_code: Optional[str] = Field(None, description="A code representing the current weather condition, useful for mapping to icons or other representations.")