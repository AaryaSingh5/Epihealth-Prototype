import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from app.aqi import category, classify_aqi_label, overall_aqi
from app.config import load_thresholds

SUPPORTED_PARAMS = {"pm10", "pm25", "no2", "o3", "co", "so2", "nh3", "pb"}


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _meets_hour_rule(reading: dict) -> bool:
    """A reading counts only if it carries valid-hour metadata meeting its CPCB rule."""
    valid_hours = reading.get("valid_hours")
    min_req = reading.get("min_hours_required")
    if valid_hours is not None and min_req is not None:
        return valid_hours >= min_req
    return False


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def city_aqi(
    readings: list[dict],
    now: datetime,
    min_stations: int = 3,
) -> dict | None:
    """
    Option 2 aggregation (city-level CPCB gate):
    1. Keep the newest valid reading per station per pollutant (CPCB validity rule).
    2. Compute each station's sub-index for each valid pollutant.
    3. City sub-index per pollutant = median of station sub-indices for that pollutant.
    4. Pollutants used = every pollutant with at least one valid station value.
    5. Overall AQI = maximum city sub-index, only if the combined pollutant set passes
       the CPCB gate (at least 3 pollutants, one of them PM2.5 or PM10).
       Otherwise aqi is None and the city sub-indices are returned.
    """
    cpcb_all = load_thresholds()["cpcb_all"]

    latest: dict[tuple, dict] = {}
    for r in readings:
        param = r.get("parameter")
        if param not in SUPPORTED_PARAMS:
            continue
        if not cpcb_all.get(param, {}).get("realtime_available", True):
            continue
        if not _meets_hour_rule(r):
            continue
        ts = parse_ts(r["utc"])
        key = (r["station_id"], param)
        if key not in latest or ts > latest[key]["ts"]:
            latest[key] = {
                "value": r["value"],
                "ts": ts,
                "station_name": r.get("station_name"),
            }

    by_station: dict = defaultdict(dict)
    station_names: dict = {}
    for (sid, param), v in latest.items():
        by_station[sid][param] = v
        if v.get("station_name"):
            station_names[sid] = v["station_name"]

    if not by_station:
        return None

    station_rows = []
    subs_by_pollutant: dict[str, list[int]] = defaultdict(list)
    exceeds_any = False

    for sid, params in by_station.items():
        values = {p: v["value"] for p, v in params.items()}
        # Validity was enforced above, so every value here is a valid reading.
        res = overall_aqi(values, hour_validity={p: True for p in params})
        if not res:
            continue

        # Assumes overall_aqi returns "sub_indices" (pollutant -> int). Verify the key name.
        sub_indices = {p: int(s) for p, s in res.get("sub_indices", {}).items()}
        if not sub_indices:
            continue

        if res.get("exceeds_scale"):
            exceeds_any = True
        for p, s in sub_indices.items():
            subs_by_pollutant[p].append(s)

        station_rows.append({
            "station_id": sid,
            "station_name": station_names.get(sid),
            "sub_indices": sub_indices,
            "pollutants_used": sorted(sub_indices),
            "dominant": max(sub_indices, key=sub_indices.get),
            "exceeds_scale": bool(res.get("exceeds_scale")),
            "ts": max(v["ts"] for v in params.values()),
        })

    if not station_rows:
        return None

    # City sub-index per pollutant: median across the stations that report it.
    city_sub_indices = {
        p: _round_half_up(median(vals))
        for p, vals in sorted(subs_by_pollutant.items())
    }
    pollutants_used = sorted(city_sub_indices)

    # Gate on the combined pollutant set (>= 3 pollutants, one of them PM2.5 or PM10).
    gate_label = classify_aqi_label(
        pollutants_used,
        hour_validity={p: True for p in pollutants_used},
    )
    gate_passed = gate_label == "cpcb_method"

    newest_utc = max(s["ts"] for s in station_rows).isoformat()
    oldest_utc = min(s["ts"] for s in station_rows).isoformat()

    stations = [
        {
            "station_id": s["station_id"],
            "station_name": s["station_name"],
            "aqi": None,
            "aqi_label": "sub_indices_only",
            "sub_indices": s["sub_indices"],
            "pollutants_used": s["pollutants_used"],
            "dominant": s["dominant"],
            "exceeds_scale": s["exceeds_scale"],
            "timestamp": s["ts"].isoformat(),
        }
        for s in station_rows
    ]

    common = {
        "sub_indices": city_sub_indices,
        "pollutants_used": pollutants_used,
        "exceeds_scale": exceeds_any,
        "stations_used": len(station_rows),
        "stations_total": len(by_station),
        "station_aqi_range": None,
        "data_timestamp": newest_utc,
        "newest_valid_reading_utc": newest_utc,
        "oldest_valid_reading_utc": oldest_utc,
        "low_confidence": len(station_rows) < min_stations,
        "stations": stations,
    }

    if gate_passed:
        overall = max(city_sub_indices.values())
        dominant = max(city_sub_indices, key=city_sub_indices.get)
        return {
            **common,
            "aqi": overall,
            "category": category(overall),
            "dominant_pollutant": dominant,
            "aqi_label": "cpcb_method",
        }

    return {
        **common,
        "aqi": None,
        "category": None,
        "dominant_pollutant": None,
        "aqi_label": "overall_not_calculable",
    }