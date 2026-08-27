def get_water_resources(lat, lon, rainfall_mm, population=None):
    status = "Normal"
    risk = "Low"

    if rainfall_mm < 1:
        status = "Low rainfall"
        risk = "Moderate drought risk"
    elif rainfall_mm > 20:
        status = "Heavy rainfall"
        risk = "Flooding risk"

    sectors = [
        {"sector": "Agriculture", "usage_percent": 65},
        {"sector": "Domestic", "usage_percent": 25},
        {"sector": "Industry", "usage_percent": 10},
    ]

    quality_indicator = {
        "status": "Safe",
        "details": "No major contamination indicators in the region dataset (simulated)."
    }

    return {
        "status": status,
        "risk": risk,
        "sectors": sectors,
        "quality": quality_indicator
    }
