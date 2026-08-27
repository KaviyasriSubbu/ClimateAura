import os
import sys
import threading
import webbrowser
import requests
import re
from flask import Flask, request, jsonify, send_from_directory
from datetime import datetime, timezone

from dotenv import load_dotenv

# ---------------- CONFIG / API KEY ----------------

# ---------------- CONFIG / API KEY ----------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_env():
    """
    Try loading .env from several possible locations:

    1) Directory of the executable (when frozen as EXE)
    2) This file's directory (backend folder when running with python app.py)
    3) Current working directory
    """
    candidates = []

    # 1) When running as a PyInstaller EXE
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, ".env"))

    # 2) Backend folder (normal python run)
    candidates.append(os.path.join(BASE_DIR, ".env"))

    # 3) Current working directory (fallback)
    candidates.append(os.path.join(os.getcwd(), ".env"))

    loaded = False
    for path in candidates:
        if os.path.exists(path):
            load_dotenv(path)
            print(f"[INFO] Loaded .env from: {path}")
            loaded = True
            break

    if not loaded:
        print("[WARNING] .env not found in any known location. "
              "Live APIs may fail (missing OPENWEATHER_API_KEY).")


load_env()

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")
if not OPENWEATHER_API_KEY:
    print("[WARNING] OPENWEATHER_API_KEY is not set. API calls will fail.")

BASE_URL = "https://api.openweathermap.org/data/2.5"
ONECALL_URL_3 = "https://api.openweathermap.org/data/3.0/onecall"
ONECALL_URL_25 = "https://api.openweathermap.org/data/2.5/onecall"
GEOCODE_URL = "http://api.openweathermap.org/geo/1.0/direct"


# ---------------- HTTP HELPER ----------------

def safe_get(url, params=None, timeout=10):
    try:
        resp = requests.get(url, params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"[ERROR] Request failed: {e}")
        return None


# ---------------- CORE DATA HELPERS ----------------

def geocode_city(city_name, limit=1):
    params = {
        "q": city_name,
        "limit": limit,
        "appid": OPENWEATHER_API_KEY,
    }
    data = safe_get(GEOCODE_URL, params)
    if not data:
        return None
    first = data[0]
    return {
        "name": first.get("name"),
        "country": first.get("country"),
        "lat": first.get("lat"),
        "lon": first.get("lon"),
    }


def get_current_weather(lat, lon):
    url = f"{BASE_URL}/weather"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
    }
    data = safe_get(url, params)
    if not data:
        return None

    return {
        "location": {
            "name": data.get("name"),
            "country": data.get("sys", {}).get("country"),
        },
        "temp": data.get("main", {}).get("temp"),
        "feels_like": data.get("main", {}).get("feels_like"),
        "humidity": data.get("main", {}).get("humidity"),
        "pressure": data.get("main", {}).get("pressure"),
        "wind_speed": data.get("wind", {}).get("speed"),
        "wind_deg": data.get("wind", {}).get("deg"),
        "weather_main": data.get("weather", [{}])[0].get("main"),
        "weather_desc": data.get("weather", [{}])[0].get("description"),
        # current rain in last 1h if available
        "rain_1h": (data.get("rain") or {}).get("1h"),
    }


def _build_forecast_from_onecall(data):
    """
    Build forecast dict from One Call payload (3.0 or 2.5).
    This has true hourly rain (1h) + UV.
    """
    hourly_raw = data.get("hourly", [])[:24]
    next_hour = hourly_raw[0] if hourly_raw else {}

    next_24h_rain = []
    hourly_temps = []
    for h in hourly_raw:
        dt_val = h.get("dt")
        rain_1h = (h.get("rain") or {}).get("1h", 0) or 0
        next_24h_rain.append({"dt": dt_val, "rain_mm": rain_1h})
        hourly_temps.append({"dt": dt_val, "temp": h.get("temp")})

    daily_raw = data.get("daily", [])[:7]
    daily = []
    for d in daily_raw:
        daily.append(
            {
                "dt": d.get("dt"),
                "temp_min": d.get("temp", {}).get("min"),
                "temp_max": d.get("temp", {}).get("max"),
                "rain_mm": d.get("rain", 0) or 0,
            }
        )

    return {
        "current_uv": data.get("current", {}).get("uvi"),
        "next_hour_rain_mm": (next_hour.get("rain") or {}).get("1h", 0) or 0,
        "next_24h_rain": next_24h_rain,
        "hourly_temps": hourly_temps,
        "daily": daily,
        "source": "onecall",
    }


def _build_forecast_from_5day(data):
    """
    Fallback: build forecast dict from 5-day / 3-hour forecast (data/2.5/forecast).

    IMPORTANT:
    - Each rain value is mm per 3 hours (exactly what API gives).
    - We DO NOT divide by 3, so this stays "real" 3-hour rainfall.
    """
    lst = data.get("list", [])
    if not lst:
        return None

    # next 24h = first 8 entries (3h * 8 = 24h)
    next_24 = lst[:8]
    next_24h_rain = []
    hourly_temps = []

    for item in next_24:
        dt_val = item.get("dt")
        rain_3h = (item.get("rain") or {}).get("3h", 0) or 0

        next_24h_rain.append({"dt": dt_val, "rain_mm": rain_3h})
        hourly_temps.append(
            {"dt": dt_val, "temp": item.get("main", {}).get("temp")}
        )

    # group by date for daily summary
    daily_map = {}
    for item in lst:
        dt_val = item.get("dt")
        d = datetime.fromtimestamp(dt_val, tz=timezone.utc).date()
        key = d.isoformat()
        entry = daily_map.setdefault(
            key, {"temps": [], "rain": 0.0, "dt": dt_val}
        )
        t_val = item.get("main", {}).get("temp")
        if t_val is not None:
            entry["temps"].append(t_val)
        rain_3h = (item.get("rain") or {}).get("3h", 0) or 0
        entry["rain"] += rain_3h

    daily = []
    for key, entry in sorted(daily_map.items()):
        temps = entry["temps"] or [None]
        temp_min = min(temps) if temps[0] is not None else None
        temp_max = max(temps) if temps[0] is not None else None
        daily.append(
            {
                "dt": entry["dt"],
                "temp_min": temp_min,
                "temp_max": temp_max,
                "rain_mm": entry["rain"],
            }
        )

    # first 3h block for "next rain"
    next_3h_rain = next_24h_rain[0]["rain_mm"] if next_24h_rain else 0

    return {
        "current_uv": None,  # UV not provided by this endpoint
        "next_hour_rain_mm": next_3h_rain,  # actually next-3h rain
        "next_24h_rain": next_24h_rain,
        "hourly_temps": hourly_temps,
        "daily": daily[:7],
        "source": "forecast3h",
    }


def get_forecast(lat, lon):
    """
    Main forecast function:
      1) Try One Call 3.0 (real hourly rain + UV).
      2) If that fails, try legacy One Call 2.5 (also has UV).
      3) If that fails, fallback to 5-day / 3h forecast (no UV, 3h rain).
    """
    common = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
        "exclude": "minutely,alerts",
    }

    # 1) One Call 3.0
    data = safe_get(ONECALL_URL_3, common)
    if data:
        return _build_forecast_from_onecall(data)

    # 2) Legacy One Call 2.5
    data = safe_get(ONECALL_URL_25, common)
    if data:
        return _build_forecast_from_onecall(data)

    # 3) Fallback to 5-day / 3h
    url = f"{BASE_URL}/forecast"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
    }
    data = safe_get(url, params)
    if data:
        return _build_forecast_from_5day(data)

    return None


def get_air_quality(lat, lon):
    url = f"{BASE_URL}/air_pollution"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
    }
    data = safe_get(url, params)
    if not data or not data.get("list"):
        return None

    air = data["list"][0]
    return {
        "aqi": air.get("main", {}).get("aqi"),
        "components": air.get("components", {}),
    }


def get_air_quality_forecast(lat, lon, hours=24):
    """Next ~24h AQI forecast (3-hour steps)."""
    url = f"{BASE_URL}/air_pollution/forecast"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": OPENWEATHER_API_KEY,
    }
    data = safe_get(url, params)
    if not data or not data.get("list"):
        return None
    steps = max(1, int(hours / 3))
    entries = data["list"][:steps]
    result = []
    for e in entries:
        result.append(
            {
                "dt": e.get("dt"),
                "aqi": e.get("main", {}).get("aqi"),
                "pm2_5": e.get("components", {}).get("pm2_5"),
                "pm10": e.get("components", {}).get("pm10"),
            }
        )
    return result


def get_water_resources(lat, lon, rainfall_mm, population=None):
    """
    Simple dynamic water recommendation:
    rainfall_mm = total over next 24h (from real forecast).
    """
    if rainfall_mm < 1:
        status = "Low rainfall"
        risk = "Drought risk – conserve water"
        sectors = [
            {"sector": "Agriculture", "usage_percent": 70},
            {"sector": "Domestic", "usage_percent": 20},
            {"sector": "Industry", "usage_percent": 10},
        ]
    elif rainfall_mm > 30:
        status = "Heavy rainfall"
        risk = "Flood / overflow risk"
        sectors = [
            {"sector": "Agriculture", "usage_percent": 60},
            {"sector": "Domestic", "usage_percent": 25},
            {"sector": "Industry", "usage_percent": 15},
        ]
    else:
        status = "Normal rainfall"
        risk = "Balanced conditions"
        sectors = [
            {"sector": "Agriculture", "usage_percent": 65},
            {"sector": "Domestic", "usage_percent": 25},
            {"sector": "Industry", "usage_percent": 10},
        ]

    quality_indicator = {
        "status": "Safe",
        "details": "Simulated quality status based on regional conditions.",
    }

    return {
        "status": status,
        "risk": risk,
        "sectors": sectors,
        "quality": quality_indicator,
    }


# ---------------- AI HELPERS ----------------

def extract_city_from_question(question: str):
    q = question.lower()
    match = re.search(r"\b(in|at)\s+([a-zA-Z\s]+)", q)
    if match:
        city_part = match.group(2)
        city_part = re.sub(
            r"\b(today|tomorrow|tonight|morning|evening|afternoon|now|currently)\b",
            "",
            city_part,
        )
        city_part = re.sub(r"[^a-zA-Z\s]", "", city_part).strip()
        city_words = city_part.split()
        if city_words:
            return " ".join(city_words[:3])
    words = re.findall(r"[a-zA-Z]+", q)
    if words:
        return words[-1]
    return None


def detect_day_offset(question: str) -> int:
    q = question.lower()
    if "tomorrow" in q or "tommorow" in q or "tommorrow" in q:
        return 1
    return 0


def has_word(q_lower: str, *words) -> bool:
    return any(w in q_lower for w in words)


# ---------------- FLASK STATIC ----------------

def get_static_folder():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "frontend")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


app = Flask(__name__, static_folder=get_static_folder(), static_url_path="")


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------- API: Weather ----------
@app.route("/api/weather")
def api_weather():
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    if lat is None or lon is None:
        return jsonify({"error": "lat and lon are required"}), 400

    current = get_current_weather(lat, lon)
    forecast = get_forecast(lat, lon)
    air = get_air_quality(lat, lon)

    if not current:
        return jsonify({"error": "Failed to fetch weather data"}), 500

    return jsonify(
        {
            "current": current,
            "forecast": forecast,
            "air_quality": air,
        }
    )


# ---------- API: Water resources ----------
@app.route("/api/water_resources")
def api_water_resources():
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    if lat is None or lon is None:
        return jsonify({"error": "lat and lon are required"}), 400

    forecast = get_forecast(lat, lon)
    next_24h = forecast["next_24h_rain"] if forecast else []

    total_rain_24h = sum(r["rain_mm"] for r in next_24h) if next_24h else 0
    water = get_water_resources(lat, lon, total_rain_24h)

    return jsonify(
        {
            "lat": lat,
            "lon": lon,
            "total_rain_24h_mm": total_rain_24h,
            "water": water,
        }
    )


# ---------- API: AQ FORECAST ----------
@app.route("/api/air_forecast")
def api_air_forecast():
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    if lat is None or lon is None:
        return jsonify({"error": "lat and lon are required"}), 400

    forecast = get_air_quality_forecast(lat, lon, hours=24)
    return jsonify({"forecast": forecast or []})


# ---------- API: AI assistant ----------
@app.route("/api/assistant", methods=["POST"])
def api_assistant():
    data = request.json or {}
    question = data.get("question", "").strip()

    if not question:
        return jsonify(
            {"answer": "Please type a question, like 'Will it rain in Chennai tomorrow?'"}
        )

    q_lower = question.lower()
    city = extract_city_from_question(question)
    if not city:
        return jsonify(
            {
                "answer": (
                    "I couldn't detect the city. Please ask like: "
                    "'Will it rain in Chennai tomorrow?'"
                )
            }
        )

    geo = geocode_city(city)
    if not geo:
        return jsonify(
            {
                "answer": (
                    f"I couldn't find the location '{city}'. "
                    "Please check the spelling."
                )
            }
        )

    lat = geo["lat"]
    lon = geo["lon"]
    day_offset = detect_day_offset(question)

    wants_rain = has_word(q_lower, "rain", "raining", "rainfall")
    wants_aqi = has_word(q_lower, "air quality", "aqi", "pollution")
    wants_temp = has_word(q_lower, "temperature", "hot", "cold", "weather")
    wants_uv = has_word(q_lower, "uv", "sunburn")
    wants_hourly = has_word(q_lower, "hourly", "next few hours", "next hours")
    wants_daily = has_word(q_lower, "daily", "7 days", "week", "weekly")
    wants_monthly = has_word(q_lower, "monthly", "month")

    current = get_current_weather(lat, lon)
    forecast = get_forecast(lat, lon)
    air = get_air_quality(lat, lon)

    if not current:
        return jsonify(
            {"answer": "I couldn't fetch live weather right now. Please try again later."}
        )

    # RAIN (24h total)
    if wants_rain and forecast:
        rain_entries = forecast.get("next_24h_rain", [])
        total_rain = sum(r.get("rain_mm", 0) for r in rain_entries)

        if total_rain <= 0.1:
            rain_msg = "No significant rain is expected"
        elif total_rain <= 5:
            rain_msg = "Light rain is possible"
        elif total_rain <= 20:
            rain_msg = "Moderate rain is likely"
        else:
            rain_msg = "Heavy rain is likely"

        when_txt = "tomorrow" if day_offset == 1 else "today (next 24 hours)"
        answer = (
            f"For {geo['name']}, {geo['country']}, {when_txt}: {rain_msg}. "
            f"Estimated total rainfall in the next 24 hours is around {total_rain:.1f} mm."
        )
        return jsonify({"answer": answer})

    # AQ / AQ forecast
    if wants_aqi:
        if day_offset == 1:
            aq_forecast = get_air_quality_forecast(lat, lon, hours=24)
            if not aq_forecast:
                return jsonify(
                    {
                        "answer": (
                            "I couldn't get air-quality forecast, "
                            "but I can show current conditions instead."
                        )
                    }
                )
            aqis = [e["aqi"] for e in aq_forecast if e.get("aqi") is not None]
            if not aqis:
                return jsonify(
                    {"answer": "No valid AQI forecast data is available at the moment."}
                )
            avg_aqi = sum(aqis) / len(aqis)
            meaning_map = {
                1: "Good",
                2: "Fair",
                3: "Moderate",
                4: "Poor",
                5: "Very poor",
            }
            rounded = round(avg_aqi)
            meaning = meaning_map.get(rounded, "Unknown")
            answer = (
                f"Short-term air-quality forecast for {geo['name']}, {geo['country']} "
                f"in the next 24 hours is around AQI {avg_aqi:.1f} (~{meaning}). "
                "Lower AQI is better."
            )
            return jsonify({"answer": answer})
        else:
            if not air:
                return jsonify(
                    {"answer": "I couldn't fetch air quality right now. Please try later."}
                )
            aqi = air.get("aqi")
            meaning = {
                1: "Good",
                2: "Fair",
                3: "Moderate",
                4: "Poor",
                5: "Very poor",
            }.get(aqi, "Unknown")
            answer = (
                f"Air quality in {geo['name']}, {geo['country']} is currently: "
                f"AQI {aqi} ({meaning}). Higher AQI means poorer air quality."
            )
            return jsonify({"answer": answer})

    # HOURLY FORECAST TEXT
    if wants_hourly and forecast:
        hourly = forecast.get("hourly_temps", [])[:6]
        if hourly:
            parts = []
            for h in hourly:
                dt_obj = datetime.fromtimestamp(h["dt"], tz=timezone.utc)
                time_txt = dt_obj.strftime("%H:%M")
                parts.append(f"{time_txt}: {h['temp']:.1f}°C")
            answer = (
                f"Next few hours in {geo['name']}, {geo['country']}: "
                + "; ".join(parts)
            )
            return jsonify({"answer": answer})

    # DAILY / WEEKLY / "MONTHLY"
    if (wants_daily or wants_monthly) and forecast:
        daily = forecast.get("daily", [])[:7]
        if daily:
            lines = []
            for d in daily:
                dt_obj = datetime.fromtimestamp(d["dt"], tz=timezone.utc)
                day_txt = dt_obj.strftime("%a")
                tmin = d["temp_min"]
                tmax = d["temp_max"]
                rain = d["rain_mm"]
                if tmin is not None and tmax is not None:
                    lines.append(
                        f"{day_txt}: {tmin:.1f}–{tmax:.1f}°C, rain ~{rain:.1f} mm"
                    )
                else:
                    lines.append(
                        f"{day_txt}: rain ~{rain:.1f} mm (temperature data unavailable)"
                    )

            if wants_monthly:
                header = (
                    "I don't have a full 30-day monthly forecast, "
                    f"but here is the next 7-day outlook for {geo['name']}, {geo['country']}: "
                )
            else:
                header = f"7-day outlook for {geo['name']}, {geo['country']}: "
            answer = header + " | ".join(lines)
            return jsonify({"answer": answer})

    # TEMPERATURE / GENERAL WEATHER
    if wants_temp:
        temp = current.get("temp")
        feels = current.get("feels_like")
        desc = current.get("weather_desc")
        answer = (
            f"In {geo['name']}, {geo['country']} right now it is {temp:.1f} °C"
            f" (feels like {feels:.1f} °C) with {desc}. "
            f"Humidity is {current.get('humidity')}% and wind speed is"
            f" {current.get('wind_speed')} m/s."
        )
        if forecast and wants_uv:
            uv = forecast.get("current_uv")
            if uv is not None:
                answer += f" Current UV index is around {uv}."
        return jsonify({"answer": answer})

    # UV ONLY
    if wants_uv and forecast:
        uv = forecast.get("current_uv")
        if uv is None:
            answer = (
                f"I could not get live UV index for {geo['name']}, {geo['country']}, "
                "because the free API does not include UV data. "
                "In general, use strong sun protection when UV is 6 or higher."
            )
        else:
            answer = (
                f"The current UV index in {geo['name']}, {geo['country']} is about {uv}. "
                "Higher values (6 and above) mean you should use strong sun protection if you go outside."
            )
        return jsonify({"answer": answer})

    # FALLBACK GENERAL SUMMARY
    temp = current.get("temp")
    desc = current.get("weather_desc")
    aqi_txt = ""
    if air and air.get("aqi") is not None:
        aqi_txt = f" The air quality index (AQI) is {air['aqi']}."

    answer = (
        f"Here's a quick overview for {geo['name']}, {geo['country']}: "
        f"{temp:.1f} °C, {desc}, humidity {current.get('humidity')}%, "
        f"wind {current.get('wind_speed')} m/s.{aqi_txt}"
    )

    return jsonify({"answer": answer})


# ---------------- MAIN ENTRY ----------------

def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    threading.Timer(2.0, open_browser).start()
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
