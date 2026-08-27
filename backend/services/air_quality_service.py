from config import OPENWEATHER_API_KEY
from services import utils

BASE_URL = "https://api.openweathermap.org/data/2.5"

def get_air_quality(lat, lon):
    url = f"{BASE_URL}/air_pollution"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
    }
    data = utils.safe_get(url, params)
    if not data or not data.get("list"):
        return None

    air = data["list"][0]
    return {
        "aqi": air.get("main", {}).get("aqi"),
        "components": air.get("components", {})
    }
