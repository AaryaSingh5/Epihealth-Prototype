from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from app.aqi import category, classify_aqi_label, overall_aqi
from app.config import load_thresholds

SUPPORTED_PARAMS = {"pm10", "pm25", "no2", "o3", "co", "so2", "nh3", "pb"}


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _meets_hour_rule(reading: dict, rules_cfg: dict) -> bool:
    """Verify a reading carries valid-hour metadata meeting CPCB / prototype rules."""
    valid_hours = reading.get("valid_hours")
    min_req = reading.get("min_hours_required")
    if valid_hours is not None and min_req is not None:
        return valid_hours >= min_req
    # Legacy readings without hour metadata do not qualify as "cpcb_method"
    return False


def city_aqi(
    readings: list[dict],
    now: datetime,
    min_stations: int = 3,
) -> dict | None:
    """
    Aggregation method: **per-station AQI first, then median across stations**
    (NOT per-pollutant median across stations).

    Freshness is defined solely by the CPCB valid-hour rules (no separate 2-hour cutoff):
    1. Skip non-realtime pollutants (e.g., Pb) and readings that fail their valid-hour rule.
    2. Keep the newest valid reading per station per pollutant.
    3. Compute one CPCB AQI per station across that station's valid pollutants.
    4. City AQI = median of the per-station AQIs (not the nearest station).
    """
    thresholds = load_thresholds()
    cpcb_all = thresholds["cpcb_all"]
    rules_cfg = thresholds["cpcb_rules"]

    latest: dict[tuple, dict] = {}
    for r in readings:
        param = r.get("parameter")
        if param not in SUPPORTED_PARAMS:
            continue
        # Skip pollutants marked non-realtime in config (e.g. Pb: manual monitoring only)
        if not cpcb_all.get(param, {}).get("realtime_available", True):
            continue
        if not _meets_hour_rule(r, rules_cfg):
            continue
        ts = parse_ts(r["utc"])
        key = (r["station_id"], param)
        if key not in latest or ts > latest[key]["ts"]:
            latest[key] = {
                "value": r["value"],
                "ts": ts,
                "station_name": r.get("station_name"),
                "hour_ok": True,
                "averaging_used": r.get("averaging_used"),
            }

    by_station: dict = defaultdict(dict)
    station_names: dict = {}
    for (sid, param), v in latest.items():
        by_station[sid][param] = v
        if v.get("station_name"):
            station_names[sid] = v["station_name"]

    station_results = []
    pollutant_hour_ok: dict[str, bool] = {}
    exceeds_scale_any = False

    for sid, params in by_station.items():
        values = {p: v["value"] for p, v in params.items()}
        hour_validity = {p: v["hour_ok"] for p, v in params.items()}
        res = overall_aqi(values, hour_validity=hour_validity)
        if res:
            if res["exceeds_scale"]:
                exceeds_scale_any = True
            for p in res["pollutants_used"]:
                pollutant_hour_ok[p] = pollutant_hour_ok.get(p, False) or hour_validity[p]
            station_results.append({
                "station_id": sid,
                "station_name": station_names.get(sid),
                "aqi": res["aqi"],
                "dominant": res["dominant"],
                "aqi_label": res["aqi_label"],
                "pollutants_used": res["pollutants_used"],
                "exceeds_scale": res["exceeds_scale"],
                "ts": max(v["ts"] for v in params.values()),
            })

    if not station_results:
        return None

    station_results.sort(key=lambda s: s["aqi"])
    aqis = [s["aqi"] for s in station_results]
    city_value = round(median(aqis))
    dominant_counts = Counter(s["dominant"] for s in station_results)
    dominant_pollutant = dominant_counts.most_common(1)[0][0]
    pollutants_used = sorted(pollutant_hour_ok.keys())
    city_label = classify_aqi_label(pollutants_used, hour_validity=pollutant_hour_ok)

    newest_utc = max(s["ts"] for s in station_results).isoformat()
    oldest_utc = min(s["ts"] for s in station_results).isoformat()

    return {
        "aqi": city_value,
        "category": category(city_value),
        "dominant_pollutant": dominant_pollutant,
        "aqi_label": city_label,
        "pollutants_used": pollutants_used,
        "exceeds_scale": exceeds_scale_any,
        "stations_used": len(station_results),
        "station_aqi_range": [min(aqis), max(aqis)],
        "data_timestamp": newest_utc,
        "newest_valid_reading_utc": newest_utc,
        "oldest_valid_reading_utc": oldest_utc,
        "low_confidence": len(station_results) < min_stations,
        "stations": [
            {
                "station_id": s["station_id"],
                "station_name": s["station_name"],
                "aqi": s["aqi"],
                "dominant": s["dominant"],
                "aqi_label": s["aqi_label"],
                "pollutants_used": s["pollutants_used"],
                "exceeds_scale": s["exceeds_scale"],
                "timestamp": s["ts"].isoformat(),
            }
            for s in station_results
        ],
    }
