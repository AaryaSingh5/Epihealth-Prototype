import httpx

URL = "https://api.open-meteo.com/v1/forecast"


async def fetch_weather(lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,uv_index",
        "daily": "temperature_2m_max,uv_index_max",
        "forecast_days": 1,
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(URL, params=params)
        r.raise_for_status()
    data = r.json()
    cur = data["current"]
    daily = data.get("daily") or {}
    daily_max_list = daily.get("temperature_2m_max") or []
    uv_max_list = daily.get("uv_index_max") or []
    return {
        "time": cur["time"],
        "temp_c": cur["temperature_2m"],
        "apparent_temp_c": cur.get("apparent_temperature"),
        "humidity_pct": cur["relative_humidity_2m"],
        "uv_index": cur.get("uv_index"),
        "today_max_c": daily_max_list[0] if daily_max_list else None,
        "today_uv_max": uv_max_list[0] if uv_max_list else None,
        "timezone": data.get("timezone"),
    }
