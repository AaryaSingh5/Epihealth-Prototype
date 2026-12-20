import asyncio
from datetime import datetime, timedelta, timezone
import logging
import os

import httpx

from app import averaging
from app.cache import TTLCache
from app.config import load_thresholds
from app.units import UnsupportedUnitError, convert_to_cpcb_unit

logger = logging.getLogger(__name__)

BASE = "https://api.openaq.org/v3"
PARAMS = {"pm25", "pm10"}
ALL_PARAMS = {"pm10", "pm25", "no2", "o3", "co", "so2", "nh3", "pb"}

# Per-sensor cache for /v3/sensors/{id}/hours (15-minute TTL)
sensor_hours_cache = TTLCache(ttl_seconds=15 * 60)

# Rate-limit guard for OpenAQ v3 (60 requests/min tier observed live during Step 5):
# Cap hourly fetches to 8 stations x up to 6 realtime CPCB pollutants (PM2.5, PM10,
# NO2, O3, CO, SO2; NH3/Pb skipped) => at most 48 sensor calls + 1 /locations = 49/min.
DEFAULT_HOURLY_MAX_STATIONS = 8
HOURLY_CONCURRENCY = 6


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


async def _fetch_sensor_hours(
    client: httpx.AsyncClient,
    sensor_id: int,
    now: datetime,
    window_hours: int,
    cache: TTLCache,
    stats: dict | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> tuple[list[dict], bool]:
    """Fetch /v3/sensors/{id}/hours with per-sensor 15-minute caching and throttling."""
    cache_key = f"sensor:{sensor_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached, True

    dt_from = (now - timedelta(hours=window_hours + 1)).isoformat().replace("+00:00", "Z")
    if semaphore is None:
        if stats is not None:
            stats["http_calls"] += 1
        r = await client.get(
            f"/sensors/{sensor_id}/hours",
            params={"datetime_from": dt_from, "limit": 100},
        )
    else:
        async with semaphore:
            if stats is not None:
                stats["http_calls"] += 1
            r = await client.get(
                f"/sensors/{sensor_id}/hours",
                params={"datetime_from": dt_from, "limit": 100},
            )
    if r.status_code == 429:
        if stats is not None:
            stats["rate_limited_429"] += 1
        logger.warning("OpenAQ 429 rate-limited on /sensors/%s/hours; skipping", sensor_id)
    r.raise_for_status()
    results = r.json().get("results", [])
    # Cache both populated and empty 200 responses so quiet sensors do not burn retries.
    cache.set(cache_key, results)
    return results, False


async def fetch_hourly_readings(
    lat: float,
    lon: float,
    radius_m: int = 25000,
    max_stations: int = DEFAULT_HOURLY_MAX_STATIONS,
    now: datetime | None = None,
    cache: TTLCache | None = None,
) -> tuple[list[dict], dict]:
    """Fetch 24h/8h averaged readings for all supported CPCB-8 pollutants via /v3/sensors/{id}/hours."""
    key = os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OPENAQ_API_KEY is not set")

    now = now or datetime.now(timezone.utc)
    cache = cache or sensor_hours_cache
    thresholds = load_thresholds()
    cpcb_all = thresholds["cpcb_all"]
    rules_cfg = thresholds["cpcb_rules"]
    stats = {"http_calls": 0, "rate_limited_429": 0}

    async with httpx.AsyncClient(
        base_url=BASE,
        headers={"X-API-Key": key},
        timeout=20,
    ) as client:
        stats["http_calls"] += 1
        r = await client.get(
            "/locations",
            params={"coordinates": f"{lat},{lon}", "radius": radius_m, "limit": 100},
        )
        if r.status_code == 429:
            stats["rate_limited_429"] += 1
            logger.warning("OpenAQ 429 rate-limited on /locations")
        r.raise_for_status()
        all_locations = r.json().get("results", [])

        pm_locations = [loc for loc in all_locations if _location_has_pm(loc)]
        pm_locations.sort(key=_location_last_ts, reverse=True)
        locations = pm_locations[:max_stations]

        sensor_tasks = []
        sensor_specs = []
        skipped_units: list[str] = []

        semaphore = asyncio.Semaphore(HOURLY_CONCURRENCY)
        for loc in locations:
            for sensor in loc.get("sensors", []):
                param = _param_name(sensor)
                if param not in ALL_PARAMS:
                    continue
                # Skip pollutants marked non-realtime in config (e.g. Pb: manual monitoring only)
                if not cpcb_all[param].get("realtime_available", True):
                    logger.info("Skipping %s sensor %s: realtime_available is false", param, sensor["id"])
                    continue
                target_unit = cpcb_all[param]["unit"]
                raw_unit = _sensor_units(sensor)
                # Validate unit early so unsupported ppb/ppm sensors are skipped and logged.
                try:
                    convert_to_cpcb_unit(0.0, raw_unit, target_unit, parameter=param)
                except UnsupportedUnitError as exc:
                    skipped_units.append(f"{loc.get('name')} ({sensor['id']}): {exc}")
                    continue

                window_hours = 24 if cpcb_all[param]["averaging_period"] == "24h" else 8
                sensor_specs.append((loc, sensor, param, raw_unit, target_unit, window_hours))
                sensor_tasks.append(
                    _fetch_sensor_hours(
                        client, sensor["id"], now, window_hours, cache,
                        stats=stats, semaphore=semaphore,
                    )
                )

        results = await asyncio.gather(*sensor_tasks, return_exceptions=True)

    logger.info(
        "OpenAQ fetch_hourly_readings complete: http_calls=%d, rate_limited_429=%d, sensors=%d",
        stats["http_calls"],
        stats["rate_limited_429"],
        len(sensor_specs),
    )

    readings: list[dict] = []
    sensors_failed = 0
    sensors_cached = 0
    stations_with_data: set[int] = set()
    stations_failed_set: set[int] = set()

    for spec, res in zip(sensor_specs, results):
        loc, sensor, param, raw_unit, target_unit, _ = spec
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
        "http_calls": stats["http_calls"],
        "rate_limited_429": stats["rate_limited_429"],
        "skipped_units": skipped_units,
        "radius_m": radius_m,
        "total_locations_checked": len(all_locations),
        "pm_stations_available": len(pm_locations),
    }
    return readings, meta
