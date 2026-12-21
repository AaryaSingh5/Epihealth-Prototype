"""Hourly window averaging and validity rules for the 8 CPCB pollutants."""

from datetime import datetime, timedelta, timezone
from statistics import fmean

from app.config import load_thresholds


def parse_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _extract_hour_ts(item: dict) -> datetime | None:
    period = item.get("period") or {}
    raw = (
        (period.get("datetimeTo") or {}).get("utc")
        or (period.get("datetimeFrom") or {}).get("utc")
        or (item.get("datetime") or {}).get("utc")
    )
    return parse_utc(raw)


def _valid_hourly_points(hours: list[dict], window_start: datetime, now: datetime) -> list[tuple[datetime, float]]:
    """Filter to valid non-negative numeric values within [window_start, now], deduplicated by hour."""
    by_hour: dict[datetime, tuple[datetime, float]] = {}
    for item in hours:
        val = item.get("value")
        if val is None:
            continue
        try:
            num = float(val)
        except (TypeError, ValueError):
            continue
        if num < 0:
            continue
        ts = _extract_hour_ts(item)
        if ts is None or ts < window_start or ts > now:
            continue
        bucket = ts.replace(minute=0, second=0, microsecond=0)
        if bucket not in by_hour or ts > by_hour[bucket][0]:
            by_hour[bucket] = (ts, num)
    return sorted(by_hour.values(), key=lambda pair: pair[0])


def compute_pollutant_mean(
    parameter: str,
    hours: list[dict],
    now: datetime,
    pollutant_cfg: dict | None = None,
    rules_cfg: dict | None = None,
) -> dict | None:
    """Compute a CPCB-period rolling mean from hourly readings for one sensor.

    Rules:
    - 24h pollutants (pm25, pm10, no2, so2, nh3, pb): require >= `min_hours_24h` (16)
      valid hours in the last 24 hours (CPCB report Section 3.7).
    - 8h pollutants (o3, co): require >= `min_hours_8h` (6) valid hours in the last
      8 hours (prototype assumption; not stated in the 2014 CPCB PDF).
    - O3: if the 8h mean exceeds `high_conc_threshold` (208 µg/m³), substitute the
      latest 1h value for the O3 sub-index (Table 3.11 footnote).
    """
    if not hours:
        return None

    thresholds = load_thresholds()
    if pollutant_cfg is None:
        pollutant_cfg = thresholds["cpcb_all"].get(parameter)
        if pollutant_cfg is None:
            return None
    if rules_cfg is None:
        rules_cfg = thresholds["cpcb_rules"]

    period = pollutant_cfg["averaging_period"]
    if period == "24h":
        window_hours = 24
        min_hours = int(rules_cfg["min_hours_24h"])
        rule_source = "CPCB report Section 3.7"
    elif period == "8h":
        window_hours = 8
        min_hours = int(rules_cfg["min_hours_8h"])
        rule_source = "prototype assumption (not in CPCB 2014 PDF)"
    else:
        raise ValueError(f"Unsupported averaging period: {period}")

    window_start = now - timedelta(hours=window_hours)
    points = _valid_hourly_points(hours, window_start, now)
    if len(points) < min_hours:
        return None

    mean_value = fmean(val for _, val in points)
    latest_ts, latest_val = points[-1]
    averaging_used = period
    effective_value = mean_value
    high_conc_threshold = pollutant_cfg.get("high_conc_threshold")

    if (
        parameter == "o3"
        and high_conc_threshold is not None
        and mean_value > high_conc_threshold
    ):
        effective_value = latest_val
        averaging_used = pollutant_cfg.get("high_conc_averaging_period", "1h")

    return {
        "parameter": parameter,
        "value": effective_value,
        "mean_value": mean_value,
        "latest_1h_value": latest_val,
        "averaging_period": period,
        "averaging_used": averaging_used,
        "valid_hours": len(points),
        "window_hours": window_hours,
        "min_hours_required": min_hours,
        "validity_rule_source": rule_source,
        "latest_ts": latest_ts,
    }
