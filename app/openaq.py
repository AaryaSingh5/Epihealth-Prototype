import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

from app import averaging
from app.cache import TTLCache
from app.config import load_thresholds
from app.ratelimit import RequestBudget
from app.units import UnsupportedUnitError, convert_to_cpcb_unit

logger = logging.getLogger(__name__)

BASE = "https://api.openaq.org/v3"
PARAMS = {"pm25", "pm10"}
ALL_PARAMS = {"pm10", "pm25", "no2", "o3", "co", "so2", "nh3", "pb"}
UG_UNITS = {"µg/m³", "ug/m3", "µg/m3", "ug/m³"}

# Per-sensor cache for /v3/sensors/{id}/hours (15-minute TTL). Empty results are cached too.
sensor_hours_cache = TTLCache(ttl_seconds=15 * 60)

# Station and request budget. These are our settings, not OpenAQ requirements.
DEFAULT_HOURLY_MAX_STATIONS = 14
DEFAULT_PER_MINUTE = 40      # target below OpenAQ's free-tier limit, leaving room for retries
BATCH_SIZE = 6               # sensor calls per batch
BATCH_PAUSE_S = 1.0          # pause between batches
MAX_RETRIES_429 = 3          # retries after a 429, each with a wait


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


def _auth_headers() -> dict:
    key = os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OPENAQ_API_KEY is not set")
    return {"X-API-Key": key}


def _retry_wait(r: httpx.Response, attempt: int) -> float:
    """Use Retry-After if OpenAQ sends it, otherwise back off exponentially. Capped at 60 s."""
    raw = r.headers.get("retry-after", "")
    try:
        return min(float(raw), 60.0)
    except ValueError:
        return min(5.0 * (2 ** attempt), 60.0)


async def get_with_budget(
    client: httpx.AsyncClient,
    budget: RequestBudget,
    url: str,
    params: dict | None = None,
) -> httpx.Response:
    """GET through the request budget. On 429, wait and retry; never retry immediately."""
    for attempt in range(MAX_RETRIES_429 + 1):
        await budget.wait_turn()
        r = await client.get(url, params=params)
        if r.status_code != 429:
            r.raise_for_status()
            return r
        budget.record_429()
        logger.warning("OpenAQ 429 on %s (attempt %d)", url, attempt + 1)
        if attempt == MAX_RETRIES_429:
            r.raise_for_status()  # give up after the last retry; caller records the failure
        await asyncio.sleep(_retry_wait(r, attempt))
    raise RuntimeError("unreachable")


async def _latest_for_location(
    client: httpx.AsyncClient,
    budget: RequestBudget,
    loc: dict,
) -> list[dict]:
    sensor_meta = {
        s["id"]: (_param_name(s), _sensor_units(s))
        for s in loc.get("sensors", [])
    }
    r = await get_with_budget(client, budget, f"/locations/{loc['id']}/latest")

    out = []
    for item in r.json().get("results", []):
        meta = sensor_meta.get(item.get("sensorsId"))
        if not meta:
            continue
        param, units = meta
        if param not in PARAMS or item.get("value") is None:
            continue
        # Drop unexpected units rather than computing a wrong AQI.
        if units and units.lower() not in UG_UNITS:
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


async def fetch_readings(
    lat: float,
    lon: float,
    radius_m: int = 25000,
    max_stations: int = 10,
    budget: RequestBudget | None = None,
) -> tuple[list[dict], dict]:
    """Latest PM2.5/PM10 readings (fallback path). Returns (readings, meta)."""
    budget = budget or RequestBudget(DEFAULT_PER_MINUTE)

    async with httpx.AsyncClient(base_url=BASE, headers=_auth_headers(), timeout=15) as client:
        r = await get_with_budget(client, budget, "/locations", params={
            "coordinates": f"{lat},{lon}",
            "radius": radius_m,
            "limit": 100,
        })
        all_locations = r.json().get("results", [])
        pm_locations = [loc for loc in all_locations if _location_has_pm(loc)]
        pm_locations.sort(key=_location_last_ts, reverse=True)
        locations = pm_locations[:max_stations]

        results = await asyncio.gather(
            *(_latest_for_location(client, budget, loc) for loc in locations),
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
        "http_calls": budget.http_calls,
        "rate_limited_429": budget.rate_limited_429,
    }
    return readings, meta


async def _fetch_sensor_hours(
    client: httpx.AsyncClient,
    budget: RequestBudget,
    sensor_id: int,
    now: datetime,
    window_hours: int,
    cache: TTLCache,
) -> tuple[list[dict], bool]:
    """Fetch /v3/sensors/{id}/hours. Cache hits make no HTTP call and use no budget."""
    cache_key = f"sensor:{sensor_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached, True

    dt_from = (now - timedelta(hours=window_hours + 1)).isoformat().replace("+00:00", "Z")
    r = await get_with_budget(
        client,
        budget,
        f"/sensors/{sensor_id}/hours",
        params={"datetime_from": dt_from, "limit": 100},
    )
    results = r.json().get("results", [])
    cache.set(cache_key, results)  # cache empty 200 responses too
    return results, False


async def fetch_hourly_readings(
    lat: float,
    lon: float,
    radius_m: int = 25000,
    max_stations: int = DEFAULT_HOURLY_MAX_STATIONS,
    now: datetime | None = None,
    cache: TTLCache | None = None,
    per_minute: int = DEFAULT_PER_MINUTE,
) -> tuple[list[dict], dict]:
    """24h/8h averaged readings for the CPCB pollutants, via /v3/sensors/{id}/hours."""
    now = now or datetime.now(timezone.utc)
    cache = cache or sensor_hours_cache
    thresholds = load_thresholds()
    cpcb_all = thresholds["cpcb_all"]
    rules_cfg = thresholds["cpcb_rules"]

    budget = RequestBudget(per_minute)
    sensor_specs: list[tuple] = []   # (loc, sensor, param, raw_unit, target_unit)
    sensor_jobs: list[tuple] = []    # (sensor_id, window_hours)
    skipped_units: list[str] = []

    async with httpx.AsyncClient(base_url=BASE, headers=_auth_headers(), timeout=20) as client:
        r = await get_with_budget(client, budget, "/locations", params={
            "coordinates": f"{lat},{lon}",
            "radius": radius_m,
            "limit": 100,
        })
        all_locations = r.json().get("results", [])
        pm_locations = [loc for loc in all_locations if _location_has_pm(loc)]
        pm_locations.sort(key=_location_last_ts, reverse=True)
        locations = pm_locations[:max_stations]

        for loc in locations:
            for sensor in loc.get("sensors", []):
                param = _param_name(sensor)
                if param not in ALL_PARAMS:
                    continue
                if not cpcb_all[param].get("realtime_available", True):
                    logger.info("Skipping %s sensor %s: realtime_available is false", param, sensor["id"])
                    continue
                target_unit = cpcb_all[param]["unit"]
                raw_unit = _sensor_units(sensor)
                try:
                    convert_to_cpcb_unit(0.0, raw_unit, target_unit, parameter=param)
                except UnsupportedUnitError as exc:
                    skipped_units.append(f"{loc.get('name')} ({sensor['id']}): {exc}")
                    continue
                window_hours = 24 if cpcb_all[param]["averaging_period"] == "24h" else 8
                sensor_specs.append((loc, sensor, param, raw_unit, target_unit))
                sensor_jobs.append((sensor["id"], window_hours))

        # Batches of sensor calls with a pause between batches. The budget paces every call.
        results: list = []
        for i in range(0, len(sensor_jobs), BATCH_SIZE):
            chunk = sensor_jobs[i:i + BATCH_SIZE]
            results.extend(await asyncio.gather(
                *(_fetch_sensor_hours(client, budget, sid, now, wh, cache) for sid, wh in chunk),
                return_exceptions=True,
            ))
            if i + BATCH_SIZE < len(sensor_jobs):
                await asyncio.sleep(BATCH_PAUSE_S)

    logger.info(
        "OpenAQ hourly fetch: stations=%d sensors=%d http_calls=%d rate_limited_429=%d",
        len(locations), len(sensor_specs), budget.http_calls, budget.rate_limited_429,
    )

    readings: list[dict] = []
    sensors_failed = 0
    sensors_cached = 0
    stations_with_data: set[int] = set()
    stations_failed_set: set[int] = set()

    for spec, res in zip(sensor_specs, results):
        loc, sensor, param, raw_unit, target_unit = spec
        if isinstance(res, Exception):
            sensors_failed += 1
            stations_failed_set.add(loc["id"])
            logger.warning("Failed /sensors/%s/hours (%s): %s", sensor["id"], param, res)
            continue

        hours, was_cached = res
        if was_cached:
            sensors_cached += 1

        converted_hours = []
        for item in hours:
            val = item.get("value")
            if val is None:
                continue
            try:
                conv_val = convert_to_cpcb_unit(float(val), raw_unit, target_unit, parameter=param)
            except (TypeError, ValueError, UnsupportedUnitError):
                continue
            converted_hours.append({**item, "value": conv_val})

        avg = averaging.compute_pollutant_mean(
            param,
            converted_hours,
            now,
            pollutant_cfg=cpcb_all[param],
            rules_cfg=rules_cfg,
        )
        if avg is None:
            continue

        stations_with_data.add(loc["id"])
        readings.append({
            "station_id": loc["id"],
            "station_name": loc.get("name"),
            "sensor_id": sensor["id"],
            "parameter": param,
            "value": avg["value"],
            "mean_value": avg["mean_value"],
            "latest_1h_value": avg["latest_1h_value"],
            "unit": target_unit,
            "averaging_period": avg["averaging_period"],
            "averaging_used": avg["averaging_used"],
            "valid_hours": avg["valid_hours"],
            "window_hours": avg["window_hours"],
            "min_hours_required": avg["min_hours_required"],
            "utc": avg["latest_ts"].isoformat(),
        })

    stations_failed = len(stations_failed_set - stations_with_data)
    meta = {
        "stations_found": len(locations),
        "stations_failed": stations_failed,
        "sensors_queried": len(sensor_specs),
        "sensors_failed": sensors_failed,
        "sensors_cached": sensors_cached,
        "http_calls": budget.http_calls,
        "rate_limited_429": budget.rate_limited_429,
        "budget_per_minute": per_minute,
        "skipped_units": skipped_units,
        "radius_m": radius_m,
        "total_locations_checked": len(all_locations),
        "pm_stations_available": len(pm_locations),
    }
    return readings, meta