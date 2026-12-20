"""CPCB National AQI sub-index and overall AQI calculation (all 8 pollutants)."""

from decimal import Decimal, ROUND_HALF_UP
import logging

from app.config import load_thresholds

logger = logging.getLogger(__name__)

# CPCB category by overall AQI value (Table 3.2 / Table 3.12)
CATEGORY_BANDS = [
    (50, "Good"),
    (100, "Satisfactory"),
    (200, "Moderate"),
    (300, "Poor"),
    (400, "Very Poor"),
    (500, "Severe"),
]

PM_POLLUTANTS = {"pm25", "pm10"}


def round_to_precision(conc: float, decimals: int) -> float:
    """Round concentration half-up to the breakpoint table precision (prototype assumption)."""
    quant = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    return float(Decimal(str(conc)).quantize(quant, rounding=ROUND_HALF_UP))


def sub_index(
    conc: float,
    bands: list[dict],
    ilo_minus_one_above: int | None = None,
) -> int:
    """Linear interpolation within the CPCB breakpoint band.

    Section 3.5 adjustment: I_LO' = I_LO - 1 when I_LO > ilo_minus_one_above (50).
    For legacy callers passing 2 args (no ilo_minus_one_above), defaults to 50.
    """
    if ilo_minus_one_above is None:
        ilo_minus_one_above = int(load_thresholds()["cpcb_rules"]["ilo_minus_one_above"])

    for b in bands:
        c_hi = b["c_hi"]
        if c_hi is None or conc <= c_hi:
            i_lo = b["i_lo"] - 1 if b["i_lo"] > ilo_minus_one_above else b["i_lo"]
            i_hi = b["i_hi"]
            if c_hi is None:
                return i_hi
            span = c_hi - b["c_lo"]
            if span <= 0:
                return i_hi
            c = max(conc, b["c_lo"])
            return round((i_hi - i_lo) / span * (c - b["c_lo"]) + i_lo)
    return bands[-1]["i_hi"]


def pollutant_sub_index(parameter: str, conc: float) -> dict | None:
    """Compute sub-index details for one pollutant using `cpcb_all` in config/thresholds.yaml."""
    if conc is None or conc < 0:
        return None

    thresholds = load_thresholds()
    cfg = thresholds["cpcb_all"].get(parameter)
    if cfg is None:
        return None

    rules_cfg = thresholds["cpcb_rules"]
    ilo_threshold = int(rules_cfg["ilo_minus_one_above"])
    decimals = int(cfg.get("rounding_decimals", 0))
    rounded_c = round_to_precision(conc, decimals)
    bands = cfg["bands"]
    severe_band = bands[-1]
    severe_top = cfg.get("severe_top_assumption")

    if rounded_c >= severe_band["c_lo"] and severe_top is None:
        logger.warning(
            "Pollutant %s concentration %s (%s) exceeds Severe lower bound %s with "
            "severe_top_assumption=null; capping sub-index at 500 with exceeds_scale=true",
            parameter,
            rounded_c,
            cfg["unit"],
            severe_band["c_lo"],
        )
        return {
            "aqi": 500,
            "exceeds_scale": True,
            "rounded_concentration": rounded_c,
            "unit": cfg["unit"],
        }

    # Find matching band where c_lo <= C <= c_hi
    for b in bands:
        c_lo = b["c_lo"]
        c_hi = b["c_hi"] if b["c_hi"] is not None else severe_top
        if c_hi is not None and c_lo <= rounded_c <= c_hi:
            i_lo = b["i_lo"] - 1 if b["i_lo"] > ilo_threshold else b["i_lo"]
            i_hi = b["i_hi"]
            span = c_hi - c_lo
            idx = i_hi if span <= 0 else round(((i_hi - i_lo) / span) * (rounded_c - c_lo) + i_lo)
            return {
                "aqi": idx,
                "exceeds_scale": False,
                "rounded_concentration": rounded_c,
                "unit": cfg["unit"],
            }

    return None


def category(aqi: int) -> str:
    for limit, name in CATEGORY_BANDS:
        if aqi <= limit:
            return name
    return "Severe"


def classify_aqi_label(
    pollutants_used: list[str] | set[str],
    hour_validity: dict[str, bool] | None = None,
) -> str:
    """Return 'cpcb_method' only if >=3 valid pollutants, >=1 PM, and all meet hour rules."""
    rules_cfg = load_thresholds()["cpcb_rules"]
    min_pollutants = int(rules_cfg["min_pollutants_cpcb_method"])
    require_pm = bool(rules_cfg["require_pm_for_cpcb_method"])

    used = set(pollutants_used)
    if hour_validity is not None:
        if any(not hour_validity.get(p, False) for p in used):
            return "indicative"

    has_count = len(used) >= min_pollutants
    has_pm = (not require_pm) or bool(used & PM_POLLUTANTS)
    return "cpcb_method" if (has_count and has_pm) else "indicative"


def overall_aqi(
    values: dict[str, float],
    hour_validity: dict[str, bool] | None = None,
) -> dict | None:
    """Compute overall CPCB AQI (max sub-index) across up to all 8 pollutants.

    Keeps existing keys (`aqi`, `dominant`, `sub_indices`) and adds
    (`aqi_label`, `pollutants_used`, `dominant_pollutant`, `exceeds_scale`).
    """
    sub_indices: dict[str, int] = {}
    exceeds_scale = False

    for param, raw_val in values.items():
        if raw_val is None or raw_val < 0:
            continue
        detail = pollutant_sub_index(param, raw_val)
        if detail is None:
            continue
        sub_indices[param] = detail["aqi"]
        if detail["exceeds_scale"]:
            exceeds_scale = True

    if not sub_indices:
        return None

    dominant = max(sub_indices, key=sub_indices.get)
    pollutants_used = sorted(sub_indices.keys())
    aqi_label = classify_aqi_label(pollutants_used, hour_validity=hour_validity)

    return {
        "aqi": sub_indices[dominant],
        "dominant": dominant,
        "dominant_pollutant": dominant,
        "sub_indices": sub_indices,
        "pollutants_used": pollutants_used,
        "aqi_label": aqi_label,
        "exceeds_scale": exceeds_scale,
    }
