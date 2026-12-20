from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app import aggregate, openaq, rules, weather
from app.cache import TTLCache
from app.config import load_cities, load_default_city, load_thresholds

app = FastAPI(
    title="EpiHealth Prototype API (Ahmedabad)",
    description=(
        "Live zone safety status fusing multi-station OpenAQ v3 air quality (CPCB scale) "
        "and Open-Meteo weather with Ahmedabad Heat Action Plan (HAP) thresholds."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

aq_cache = TTLCache(ttl_seconds=15 * 60)    # station readings change slowly; OpenAQ takes ~4-5s
wx_cache = TTLCache(ttl_seconds=30 * 60)    # weather is fine at 30-minute freshness


@app.get("/health")
def health():
    return {
        "status": "ok",
        "default_city": load_default_city(),
        "configured_cities": list(load_cities().keys()),
    }


@app.get("/cities")
def list_cities():
    return list(load_cities().keys())


@app.get("/zone-status")
async def zone_status(
    city: Optional[str] = Query(None, description="Configured city name (default: ahmedabad)"),
    lat: Optional[float] = Query(None, ge=-90.0, le=90.0, description="Custom latitude"),
    lon: Optional[float] = Query(None, ge=-180.0, le=180.0, description="Custom longitude"),
):
    if (lat is None) != (lon is None):
        raise HTTPException(400, detail="Provide both 'lat' and 'lon', or neither.")

    cities = load_cities()
    default_city = load_default_city()

    if city is not None:
        city_key = city.strip().lower()
        if city_key not in cities:
            raise HTTPException(404, detail=f"Unknown city. Options: {list(cities)}")
        cfg = cities[city_key]
        resolved_city = city_key
        lat = cfg["lat"] if lat is None else lat
        lon = cfg["lon"] if lon is None else lon
    elif lat is not None and lon is not None:
        cfg = cities[default_city]
        resolved_city = "custom"
    else:
        cfg = cities[default_city]
        resolved_city = default_city
        lat = cfg["lat"]
        lon = cfg["lon"]

    radius_m = cfg.get("radius_m", 25000)
    now = datetime.now(timezone.utc)
    key = f"{round(lat, 2)},{round(lon, 2)},{radius_m}"
    errors: list[str] = []

    # Air quality (cached; do not cache failures, empty, or all-stale results)
    aq_cached_flag = False
    cached_aq = aq_cache.get(key)
    if cached_aq is not None:
        readings, aq_meta = cached_aq
        aq_cached_flag = True
        air = aggregate.city_aqi(readings, now)
    else:
        air = None
        try:
            readings, aq_meta = await openaq.fetch_hourly_readings(
                lat, lon, radius_m=radius_m, now=now
            )
            all_failed = (
                aq_meta["stations_found"] > 0
                and aq_meta["stations_failed"] == aq_meta["stations_found"]
            )
            if all_failed:
                errors.append(
                    f"air quality: all {aq_meta['stations_found']} nearby stations failed to respond"
                )
            else:
                if aq_meta["stations_failed"] > 0:
                    errors.append(
                        f"air quality: {aq_meta['stations_failed']} of "
                        f"{aq_meta['stations_found']} stations failed to respond"
                    )
                if readings:
                    air = aggregate.city_aqi(readings, now)
                    if air is not None:
                        aq_cache.set(key, (readings, aq_meta))
                else:
                    errors.append("air quality: no stations with recent readings near this point")
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"air quality: {e}")
            readings = []
            aq_meta = {"stations_found": 0, "stations_failed": 0, "radius_m": radius_m}

    if air is not None:
        air.update(aq_meta)
    elif readings:
        newest_ts = max(
            (aggregate.parse_ts(r["utc"]) for r in readings if r.get("utc")),
            default=None,
        )
        if newest_ts is not None:
            age_min = round((now - newest_ts).total_seconds() / 60)
            errors.append(
                f"air quality: {len(readings)} reading(s) from {aq_meta['stations_found']} station(s) "
                f"were all older than 2 hours (newest: {newest_ts.isoformat()}, {age_min} min ago)"
            )
        else:
            errors.append(
                f"air quality: {len(readings)} reading(s) returned but none had valid PM2.5/PM10 values"
            )

    # Weather (cached)
    wx_cached_flag = False
    wx = wx_cache.get(key)
    if wx is not None:
        wx_cached_flag = True
    else:
        try:
            wx = await weather.fetch_weather(lat, lon)
            wx_cache.set(key, wx)
        except httpx.HTTPError as e:
            errors.append(f"weather: {e}")
            wx = None

    if air is None and wx is None:
        raise HTTPException(503, detail=errors or "No data available")

    heat_cfg = load_thresholds()["heat"][cfg["heat_thresholds"]]
    today_max = wx["today_max_c"] if wx else None
    heat_info = rules.heat_assessment(today_max, heat_cfg)
    status = rules.build_status(air, wx, heat_info)

    return {
        "city": resolved_city,
        "lat": lat,
        "lon": lon,
        "aqi_scale": cfg["aqi_scale"],
        "aqi_label": air["aqi_label"] if air is not None else "indicative",
        "pollutants_used": air["pollutants_used"] if air is not None else [],
        "dominant_pollutant": air["dominant_pollutant"] if air is not None else None,
        "exceeds_scale": air["exceeds_scale"] if air is not None else False,
        "air": air,
        "weather": wx,
        "status": status,
        "cache": {"air": aq_cached_flag, "weather": wx_cached_flag},
        "errors": errors,
        "generated_at": now.isoformat(),
        "data_sources": ["OpenAQ v3", "Open-Meteo"],
    }
