from config import OPENWEATHER_API_KEY
from services import utils

BASE_URL = "https://api.openweathermap.org/data/2.5"
ONECALL_URL = "https://api.openweathermap.org/data/3.0/onecall"

def get_current_weather(lat, lon):
    url = f"{BASE_URL}/weather"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric"
    }
    data = utils.safe_get(url, params)
    if not data:
        return None

    return {
        "location": {
            "name": data.get("name"),
            "country": data.get("sys", {}).get("country")
        },
        "temp": data.get("main", {}).get("temp"),
        "feels_like": data.get("main", {}).get("feels_like"),
        "humidity": data.get("main", {}).get("humidity"),
        "pressure": data.get("main", {}).get("pressure"),
        "wind_speed": data.get("wind", {}).get("speed"),
        "wind_deg": data.get("wind", {}).get("deg"),
        "weather_main": data.get("weather", [{}])[0].get("main"),
        "weather_desc": data.get("weather", [{}])[0].get("description")
    }

def get_forecast(lat, lon):
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
        "exclude": "minutely,alerts"
    }
    data = utils.safe_get(ONECALL_URL, params)
    if not data:
        return None

    next_hour = data.get("hourly", [])[0] if data.get("hourly") else {}
    next_24h = data.get("hourly", [])[:24]

    next_24h_rain = []
    for h in next_24h:
        next_24h_rain.append({
            "dt": h.get("dt"),
            "rain_mm": h.get("rain", {}).get("1h", 0)
        })

    return {
        "current_uv": data.get("current", {}).get("uvi"),
        "next_hour_rain_mm": next_hour.get("rain", {}).get("1h", 0),
        "next_24h_rain": next_24h_rain
    }
