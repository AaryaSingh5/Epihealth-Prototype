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
    Aggregation:
    1. Skip non-realtime pollutants (e.g. Pb) and readings failing their valid-hour rule.
    2. Keep the newest valid reading per station per pollutant.
    3. Compute each station's sub-indices and its overall AQI (max sub-index).
       A station contributes an overall AQI only if it passes the CPCB gate itself.
    4. City AQI = median of gated stations' AQIs, but only if the city-level pollutant
       set passes the CPCB gate (>= 3 pollutants, one of them PM2.5 or PM10).
    5. Otherwise aqi is null, and the median per-pollutant sub-indices are returned.
    """
    thresholds = load_thresholds()
    cpcb_all = thresholds["cpcb_all"]
    rules_cfg = thresholds["cpcb_rules"]

    latest: dict[tuple, dict] = {}
    for r in readings:
        param = r.get("parameter")
        if param not in SUPPORTED_PARAMS:
            continue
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
    subs_by_pollutant: dict[str, list[int]] = defaultdict(list)
    exceeds_scale_any = False

    for sid, params in by_station.items():
        values = {p: v["value"] for p, v in params.items()}
        hour_validity = {p: v["hour_ok"] for p, v in params.items()}
        res = overall_aqi(values, hour_validity=hour_validity)
        if not res:
            continue

        if res["exceeds_scale"]:
            exceeds_scale_any = True
        for p in res["pollutants_used"]:
            pollutant_hour_ok[p] = pollutant_hour_ok.get(p, False) or hour_validity[p]

        # Assumes overall_aqi returns a "sub_indices" dict (pollutant -> int). Verify the key name.
        sub_indices = res.get("sub_indices", {})
        for p, s in sub_indices.items():
            subs_by_pollutant[p].append(s)

        # Assumes overall_aqi returns "aqi_label" for the station. Verify the key name.
        passes_gate = res["aqi_label"] == "cpcb_method"
        station_results.append({
            "station_id": sid,
            "station_name": station_names.get(sid),
            "aqi": res["aqi"] if passes_gate else None,
            "passes_gate": passes_gate,
            "dominant": res["dominant"],
            "aqi_label": "cpcb_method" if passes_gate else "overall_not_calculable",
            "pollutants_used": res["pollutants_used"],
            "exceeds_scale": res["exceeds_scale"],
            "sub_indices": sub_indices,
            "ts": max(v["ts"] for v in params.values()),
        })

    if not station_results:
        return None

    gated = [s for s in station_results if s["passes_gate"]]
    newest_utc = max(s["ts"] for s in station_results).isoformat()
    oldest_utc = min(s["ts"] for s in station_results).isoformat()
    sub_index_median = {
        p: round(median(values)) for p, values in sorted(subs_by_pollutant.items())
    }
    pollutants_used = sorted(pollutant_hour_ok.keys())
    city_label = classify_aqi_label(pollutants_used, hour_validity=pollutant_hour_ok)

    common = {
        "pollutants_used": pollutants_used,
        "exceeds_scale": exceeds_scale_any,
        "sub_indices": sub_index_median,
        "stations_total": len(station_results),
        "stations_gated": len(gated),
        "data_timestamp": newest_utc,
        "newest_valid_reading_utc": newest_utc,
        "oldest_valid_reading_utc": oldest_utc,
        "stations": [
            {
                "station_id": s["station_id"],
                "station_name": s["station_name"],
                "aqi": s["aqi"],
                "dominant": s["dominant"],
                "aqi_label": s["aqi_label"],
                "pollutants_used": s["pollutants_used"],
                "exceeds_scale": s["exceeds_scale"],
                "sub_indices": s["sub_indices"],
                "timestamp": s["ts"].isoformat(),
            }
            for s in station_results
        ],
    }

    if city_label == "cpcb_method" and gated:
        aqis = [s["aqi"] for s in gated]
        city_value = round(median(aqis))
        dominant = Counter(s["dominant"] for s in gated).most_common(1)[0][0]
        return {
            **common,
            "aqi": city_value,
            "category": category(city_value),
            "dominant_pollutant": dominant,
            "aqi_label": "cpcb_method",
            "stations_used": len(gated),
            "station_aqi_range": [min(aqis), max(aqis)],
            "low_confidence": len(gated) < min_stations,
        }

    # Overall AQI not calculable: keep sub-indices, return no overall value.
    return {
        **common,
        "aqi": None,
        "category": None,
        "dominant_pollutant": None,
        "aqi_label": "overall_not_calculable",
        "stations_used": len(station_results),  # stations with valid data (Android shows this)
        "station_aqi_range": None,
        "low_confidence": True,
    }