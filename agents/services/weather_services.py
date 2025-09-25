from langchain_core.tools import tool, InjectedToolCallId
import openmeteo_requests

import json
import pandas as pd
import requests_cache
from retry_requests import retry

# Setup the Open-Meteo API client with cache and retry on error
cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
openmeteo = openmeteo_requests.Client(session = retry_session)

# WMO weather code mapping (https://open-meteo.com/en/docs#latitude=52.52&longitude=13.41&hourly=temperature_2m)
WMO_WEATHER_CODE_MAP = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

def test_weather_service():
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": 52.52,
        "longitude": 13.41,
        "daily": ["weather_code", "temperature_2m_max", "temperature_2m_min", "wind_speed_10m_max", "wind_direction_10m_dominant"],
        "timezone": "Asia/Singapore",
    }
    responses = openmeteo.weather_api(url, params=params)

    # Process first location. Add a for-loop for multiple locations or weather models
    response = responses[0]
    print(f"Coordinates: {response.Latitude()}°N {response.Longitude()}°E")
    print(f"Elevation: {response.Elevation()} m asl")
    print(f"Timezone: {response.Timezone()}{response.TimezoneAbbreviation()}")
    print(f"Timezone difference to GMT+0: {response.UtcOffsetSeconds()}s")

    # Process daily data. The order of variables needs to be the same as requested.
    daily = response.Daily()
    daily_weather_code = daily.Variables(0).ValuesAsNumpy()
    daily_temperature_2m_max = daily.Variables(1).ValuesAsNumpy()
    daily_temperature_2m_min = daily.Variables(2).ValuesAsNumpy()
    daily_wind_speed_10m_max = daily.Variables(3).ValuesAsNumpy()
    daily_wind_direction_10m_dominant = daily.Variables(4).ValuesAsNumpy()

    daily_data = {"date": pd.date_range(
        start = pd.to_datetime(daily.Time(), unit = "s", utc = True),
        end = pd.to_datetime(daily.TimeEnd(), unit = "s", utc = True),
        freq = pd.Timedelta(seconds = daily.Interval()),
        inclusive = "left"
    )}

    daily_data["weather_code"] = daily_weather_code
    daily_data["temperature_2m_max"] = daily_temperature_2m_max
    daily_data["temperature_2m_min"] = daily_temperature_2m_min
    daily_data["wind_speed_10m_max"] = daily_wind_speed_10m_max
    daily_data["wind_direction_10m_dominant"] = daily_wind_direction_10m_dominant

    daily_dataframe = pd.DataFrame(data = daily_data)
    print("\nDaily data\n", daily_dataframe)

class WeatherService:
    @staticmethod
    @tool(name_or_callable="get_weather_by_location", description="Get the current weather and forecast for a given location.")
    def get_weather_by_location(location: str, days: int = 3) -> str:
        """Fetch weather information for a given location and number of days.
        Returns a JSON string with keys: type, message, weather (array of WeatherInfo-like dicts).
        """
        try:
            # Validate days
            if not isinstance(days, int) or days <= 0:
                return json.dumps({"type": "error", "message": "Parameter 'days' must be a positive integer."}, ensure_ascii=False)
            # Open-Meteo supports up to ~16 days for daily forecasts
            if days > 16:
                days = 16

            # Geocoding to get latitude and longitude
            geocode_url = f"https://geocoding-api.open-meteo.com/v1/search?name={location}&count=1"
            geocode_response = retry_session.get(geocode_url)
            geocode_response.raise_for_status()
            geocode_data = geocode_response.json()

            if "results" not in geocode_data or not geocode_data["results"]:
                return json.dumps({"type": "error", "message": f"Location '{location}' not found."}, ensure_ascii=False)

            geor = geocode_data["results"][0]
            lat = geor["latitude"]
            lon = geor["longitude"]
            loc_name_parts = [geor.get("name")]
            for key in ("admin1", "admin2", "country"):
                if geor.get(key):
                    loc_name_parts.append(geor[key])
            loc_label = ", ".join([p for p in loc_name_parts if p])

            # Fetch weather data using Open-Meteo client
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": lat,
                "longitude": lon,
                "daily": ["weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum", "wind_speed_10m_max"],
                "timezone": "auto",
                "forecast_days": days,
            }
            responses = openmeteo.weather_api(url, params=params)
            if not responses:
                return json.dumps({"type": "error", "message": f"Could not retrieve weather data for '{location}'."}, ensure_ascii=False)

            # Process the first location response
            response = responses[0]
            daily = response.Daily()
            if daily is None:
                return json.dumps({"type": "error", "message": f"Daily forecast data unavailable for '{location}'."}, ensure_ascii=False)

            # Extract variables in the exact order they were requested
            daily_weather_code = daily.Variables(0).ValuesAsNumpy()
            daily_temperature_2m_max = daily.Variables(1).ValuesAsNumpy()
            daily_temperature_2m_min = daily.Variables(2).ValuesAsNumpy()
            daily_precipitation_sum = daily.Variables(3).ValuesAsNumpy()
            daily_wind_speed_10m_max = daily.Variables(4).ValuesAsNumpy()

            # Build date range
            dates = pd.date_range(
                start=pd.to_datetime(daily.Time(), unit="s", utc=True),
                end=pd.to_datetime(daily.TimeEnd(), unit="s", utc=True),
                freq=pd.Timedelta(seconds=daily.Interval()),
                inclusive="left",
            )

            tz_raw = response.Timezone()
            tz = tz_raw.decode("utf-8", errors="ignore") if isinstance(tz_raw, (bytes, bytearray)) else str(tz_raw)
            # Construct structured forecast
            forecast_items = []
            # Determine 'today' in local timezone
            try:
                today_local = pd.Timestamp.now(tz=tz).date()
            except Exception:
                today_local = pd.Timestamp.utcnow().date()

            lines = [f"Here’s the {min(days, len(dates))}-day forecast for {loc_label} at {round(float(lat), 4)}, {round(float(lon), 4)} (timezone: {tz}):\n"]
            for i in range(min(len(dates), len(daily_temperature_2m_max), days)):
                date_val = dates[i].date()
                date_str = date_val.isoformat()
                temp_max = round(float(daily_temperature_2m_max[i]), 1)
                temp_min = round(float(daily_temperature_2m_min[i]), 1)
                precipitation = round(float(daily_precipitation_sum[i]), 1)
                windspeed = round(float(daily_wind_speed_10m_max[i]), 1)
                weather_code = int(daily_weather_code[i])
                condition = WMO_WEATHER_CODE_MAP.get(weather_code, "Unknown")
                is_today = (date_val == today_local)
                tag_today = " (today)" if is_today else ""
                precip_phrase = f"Precipitation ~{precipitation} mm." if precipitation > 0 else "No precipitation expected."
                lines.append(f"- {date_str}{tag_today}: {condition}. High {temp_max}°C, low {temp_min}°C. {precip_phrase} Max wind ~{windspeed} km/h.")
                forecast_items.append({
                    "date": date_str,
                    "condition": condition,
                    "weather_code": weather_code,
                    "high_temp_c": temp_max,
                    "low_temp_c": temp_min,
                    "precipitation_mm": precipitation,
                    "max_wind_kmh": windspeed,
                    "is_today": is_today,
                })

            message = "\n".join(lines)

            payload = {
                "type": "weather_result",
                "message": message,
                "metadata": {
                    "location_label": loc_label,
                    "latitude": float(lat),
                    "longitude": float(lon),
                    "timezone": tz,
                    "days": min(days, len(dates)),
                },
                "weather": [
                    {
                        "location": loc_label,
                        "temperature": None,
                        "humidity": None,
                        "condition": forecast_items[0]["condition"] if forecast_items else None,
                        "wind_direction": None,
                        "maximum_wind_speed": max([it["max_wind_kmh"] for it in forecast_items]) if forecast_items else None,
                        "forecast": forecast_items,
                        "weather_code": str(forecast_items[0]["weather_code"]) if forecast_items else None,
                    }
                ],
            }
            return json.dumps(payload, ensure_ascii=False)

        except Exception as e:
            return json.dumps({"type": "error", "message": f"An error occurred while fetching weather data: {e}"}, ensure_ascii=False)

    @staticmethod
    @tool(name_or_callable="get_weather_by_coordinates", description="Get the current weather and forecast for given latitude and longitude.")
    def get_weather_by_coordinates(latitude: float, longitude: float, days: int = 3) -> str:
        """Fetch weather information for given latitude and longitude.
        Returns a JSON string with keys: type, message, weather (array of WeatherInfo-like dicts).
        """
        try:
            # Validate params
            if latitude is None or longitude is None:
                return json.dumps({"type": "error", "message": "Latitude and longitude are required."}, ensure_ascii=False)
            if not (-90 <= float(latitude) <= 90 and -180 <= float(longitude) <= 180):
                return json.dumps({"type": "error", "message": "Latitude must be between -90 and 90, and longitude between -180 and 180."}, ensure_ascii=False)
            if not isinstance(days, int) or days <= 0:
                return json.dumps({"type": "error", "message": "Parameter 'days' must be a positive integer."}, ensure_ascii=False)
            if days > 16:
                days = 16

            # Fetch weather data using Open-Meteo client
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": latitude,
                "longitude": longitude,
                "daily": ["weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum", "wind_speed_10m_max"],
                "timezone": "auto",
                "forecast_days": days,
            }
            responses = openmeteo.weather_api(url, params=params)
            if not responses:
                return json.dumps({"type": "error", "message": f"Could not retrieve weather data for coordinates ({latitude}, {longitude})."}, ensure_ascii=False)

            # Process the first location response
            response = responses[0]
            daily = response.Daily()
            if daily is None:
                return json.dumps({"type": "error", "message": f"Daily forecast data unavailable for coordinates ({latitude}, {longitude})."}, ensure_ascii=False)

            # Extract variables in the exact order they were requested
            daily_weather_code = daily.Variables(0).ValuesAsNumpy()
            daily_temperature_2m_max = daily.Variables(1).ValuesAsNumpy()
            daily_temperature_2m_min = daily.Variables(2).ValuesAsNumpy()
            daily_precipitation_sum = daily.Variables(3).ValuesAsNumpy()
            daily_wind_speed_10m_max = daily.Variables(4).ValuesAsNumpy()

            # Build date range
            dates = pd.date_range(
                start=pd.to_datetime(daily.Time(), unit="s", utc=True),
                end=pd.to_datetime(daily.TimeEnd(), unit="s", utc=True),
                freq=pd.Timedelta(seconds=daily.Interval()),
                inclusive="left",
            )

            tz_raw = response.Timezone()
            tz = tz_raw.decode("utf-8", errors="ignore") if isinstance(tz_raw, (bytes, bytearray)) else str(tz_raw)
            # Construct structured forecast
            forecast_items = []
            try:
                today_local = pd.Timestamp.now(tz=tz).date()
            except Exception:
                today_local = pd.Timestamp.utcnow().date()

            lines = [f"Here’s the {min(days, len(dates))}-day forecast for {round(float(latitude), 4)}, {round(float(longitude), 4)} (timezone: {tz}):\n"]
            for i in range(min(len(dates), len(daily_temperature_2m_max), days)):
                date_val = dates[i].date()
                date_str = date_val.isoformat()
                temp_max = round(float(daily_temperature_2m_max[i]), 1)
                temp_min = round(float(daily_temperature_2m_min[i]), 1)
                precipitation = round(float(daily_precipitation_sum[i]), 1)
                windspeed = round(float(daily_wind_speed_10m_max[i]), 1)
                weather_code = int(daily_weather_code[i])
                condition = WMO_WEATHER_CODE_MAP.get(weather_code, "Unknown")
                is_today = (date_val == today_local)
                tag_today = " (today)" if is_today else ""
                precip_phrase = f"Precipitation ~{precipitation} mm." if precipitation > 0 else "No precipitation expected."
                lines.append(f"- {date_str}{tag_today}: {condition}. High {temp_max}°C, low {temp_min}°C. {precip_phrase} Max wind ~{windspeed} km/h.")
                forecast_items.append({
                    "date": date_str,
                    "condition": condition,
                    "weather_code": weather_code,
                    "high_temp_c": temp_max,
                    "low_temp_c": temp_min,
                    "precipitation_mm": precipitation,
                    "max_wind_kmh": windspeed,
                    "is_today": is_today,
                })

            message = "\n".join(lines)

            payload = {
                "type": "weather_result",
                "message": message,
                "metadata": {
                    "location_label": f"{round(float(latitude), 4)}, {round(float(longitude), 4)}",
                    "latitude": float(latitude),
                    "longitude": float(longitude),
                    "timezone": tz,
                    "days": min(days, len(dates)),
                },
                "weather": [
                    {
                        "location": f"{round(float(latitude), 4)}, {round(float(longitude), 4)}",
                        "temperature": None,
                        "humidity": None,
                        "condition": forecast_items[0]["condition"] if forecast_items else None,
                        "wind_direction": None,
                        "maximum_wind_speed": max([it["max_wind_kmh"] for it in forecast_items]) if forecast_items else None,
                        "forecast": forecast_items,
                        "weather_code": str(forecast_items[0]["weather_code"]) if forecast_items else None,
                    }
                ],
            }
            return json.dumps(payload, ensure_ascii=False)

        except Exception as e:
            return json.dumps({"type": "error", "message": f"An error occurred while fetching weather data: {e}"}, ensure_ascii=False)
