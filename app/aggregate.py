from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from app.aqi import category, overall_aqi


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def city_aqi(readings: list[dict], now: datetime,
             max_age_minutes: int = 120, min_stations: int = 3) -> dict | None:
    """
    1. Drop stale readings (sensor freshness).
    2. Keep the newest reading per station per pollutant.
    3. Compute one CPCB AQI per station.
    4. City AQI = median of station AQIs (not the nearest station).
    """
    cutoff = now - timedelta(minutes=max_age_minutes)

    latest: dict[tuple, dict] = {}
    stale_dropped = 0
    for r in readings:
        if r.get("parameter") not in ("pm25", "pm10"):
            continue
        ts = parse_ts(r["utc"])
        if ts < cutoff:
            stale_dropped += 1
            continue
        key = (r["station_id"], r["parameter"])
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

    station_results = []
    for sid, params in by_station.items():
        res = overall_aqi({p: v["value"] for p, v in params.items()})
        if res:
            station_results.append({
                "station_id": sid,
                "station_name": station_names.get(sid),
                "aqi": res["aqi"],
                "dominant": res["dominant"],
                "ts": max(v["ts"] for v in params.values()),
            })

    if not station_results:
        return None

    station_results.sort(key=lambda s: s["aqi"])
    aqis = [s["aqi"] for s in station_results]
    city_value = round(median(aqis))
    dominant_counts = Counter(s["dominant"] for s in station_results)
    dominant_pollutant = dominant_counts.most_common(1)[0][0]

    return {
        "aqi": city_value,
        "category": category(city_value),
        "dominant_pollutant": dominant_pollutant,
        "stations_used": len(station_results),
        "stale_readings_dropped": stale_dropped,
        "station_aqi_range": [min(aqis), max(aqis)],
        "data_timestamp": max(s["ts"] for s in station_results).isoformat(),
        "low_confidence": len(station_results) < min_stations,
        "stations": [
            {
                "station_id": s["station_id"],
                "station_name": s["station_name"],
                "aqi": s["aqi"],
                "dominant": s["dominant"],
                "timestamp": s["ts"].isoformat(),
            }
            for s in station_results
        ],
    }
