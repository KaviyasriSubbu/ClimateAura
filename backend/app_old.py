import os
import sys
import threading
import webbrowser

from flask import Flask, request, jsonify, send_from_directory
from services.weather_service import get_current_weather, get_forecast, get_air_quality
from services.water_service import get_water_resources


def get_static_folder():
    """
    When running as a normal script:
        backend/ -> ../frontend
    When running as PyInstaller .exe:
        sys._MEIPASS/frontend
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        # In bundled exe
        return os.path.join(sys._MEIPASS, "frontend")
    # In normal python run
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


app = Flask(__name__, static_folder=get_static_folder(), static_url_path="")


# ---------- FRONTEND ----------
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

    return jsonify({
        "current": current,
        "forecast": forecast,
        "air_quality": air
    })


# ---------- API: Comparison ----------
@app.route("/api/compare")
def api_compare():
    try:
        lat1 = float(request.args.get("lat1"))
        lon1 = float(request.args.get("lon1"))
        lat2 = float(request.args.get("lat2"))
        lon2 = float(request.args.get("lon2"))
    except (TypeError, ValueError):
        return jsonify({"error": "lat1, lon1, lat2, lon2 are required"}), 400

    loc1 = get_current_weather(lat1, lon1)
    loc2 = get_current_weather(lat2, lon2)

    if not loc1 or not loc2:
        return jsonify({"error": "Failed to fetch data for one or both locations"}), 500

    return jsonify({
        "region1": loc1,
        "region2": loc2
    })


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

    return jsonify({
        "lat": lat,
        "lon": lon,
        "total_rain_24h_mm": total_rain_24h,
        "water": water
    })


# ---------- API: Simple AI assistant (stub) ----------
@app.route("/api/assistant", methods=["POST"])
def api_assistant():
    data = request.json or {}
    question = data.get("question", "")

    reply = (
        "This is a placeholder AI assistant. "
        "In a full implementation, I would parse your question, fetch live weather/air-quality data "
        "for the requested city and time, and answer accordingly."
    )

    return jsonify({"answer": reply})


def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    # Open browser automatically after server starts
    threading.Timer(1.5, open_browser).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
