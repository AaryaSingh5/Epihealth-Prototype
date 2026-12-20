import asyncio
from datetime import datetime, timezone
import os

import httpx

BASE = "https://api.openaq.org/v3"
PARAMS = {"pm25", "pm10"}


def _param_name(sensor: dict) -> str:
    p = sensor.get("parameter") or {}
    name = p.get("name") or sensor.get("name") or ""
    return name.lower().replace(".", "")  # "pm2.5" -> "pm25"


def _sensor_units(sensor: dict) -> str:
    p = sensor.get("parameter") or {}
    return (p.get("units") or "").strip()


def _location_has_pm(loc: dict) -> bool:
    return any(_param_name(s) in PARAMS for s in loc.get("sensors", []))


def _location_last_ts(loc: dict) -> datetime:
    raw = (loc.get("datetimeLast") or {}).get("utc")
    if not raw:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


async def _latest_for_location(client: httpx.AsyncClient, loc: dict) -> list[dict]:
    sensor_meta = {
        s["id"]: (_param_name(s), _sensor_units(s))
        for s in loc.get("sensors", [])
    }
    r = await client.get(f"/locations/{loc['id']}/latest")
    r.raise_for_status()

    out = []
    for item in r.json().get("results", []):
        meta = sensor_meta.get(item.get("sensorsId"))
        if not meta:
            continue
        param, units = meta
        if param not in PARAMS or item.get("value") is None:
            continue
        # OpenAQ reports PM2.5/PM10 in µg/m³; drop unexpected units instead of miscomputing AQI.
        if units and units.lower() not in ("µg/m³", "ug/m3", "µg/m3", "ug/m³"):
            continue
        utc = (item.get("datetime") or {}).get("utc")
        if not utc:
            continue
        out.append({
            "station_id": loc["id"],
            "station_name": loc.get("name"),
            "parameter": param,
            "value": float(item["value"]),
            "unit": units or "µg/m³",
            "utc": utc,
        })
    return out


async def fetch_readings(lat: float, lon: float,
                         radius_m: int = 25000, max_stations: int = 10) -> tuple[list[dict], dict]:
    """Return (readings, meta) for PM2.5/PM10 from nearby OpenAQ v3 stations."""
    key = os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OPENAQ_API_KEY is not set")

    async with httpx.AsyncClient(base_url=BASE, headers={"X-API-Key": key},
                                 timeout=15) as client:
        r = await client.get("/locations", params={
            "coordinates": f"{lat},{lon}",
            "radius": radius_m,
            "limit": 100,
        })
        r.raise_for_status()
        all_locations = r.json().get("results", [])
        # Filter to PM2.5/PM10 stations and prioritize the most recently updated ones
        # so inactive or non-PM stations do not crowd out live sensors.
        pm_locations = [loc for loc in all_locations if _location_has_pm(loc)]
        pm_locations.sort(key=_location_last_ts, reverse=True)
        locations = pm_locations[:max_stations]

        # Query stations in parallel; one slow or failing station shouldn't block the rest.
        results = await asyncio.gather(
            *(_latest_for_location(client, loc) for loc in locations),
            return_exceptions=True,
        )

    readings: list[dict] = []
    failed_stations = 0
    for res in results:
        if isinstance(res, Exception):
            failed_stations += 1
            continue
        readings.extend(res)

    meta = {
        "stations_found": len(locations),
        "stations_failed": failed_stations,
        "radius_m": radius_m,
        "total_locations_checked": len(all_locations),
        "pm_stations_available": len(pm_locations),
    }
    return readings, meta
