from app.config import load_thresholds

# CPCB category by overall AQI value
CATEGORY_BANDS = [
    (50, "Good"),
    (100, "Satisfactory"),
    (200, "Moderate"),
    (300, "Poor"),
    (400, "Very Poor"),
    (500, "Severe"),
]


def sub_index(conc: float, bands: list[dict]) -> int:
    """Linear interpolation within the CPCB breakpoint band."""
    for b in bands:
        if conc <= b["c_hi"]:
            span = b["c_hi"] - b["c_lo"]
            if span <= 0:
                return b["i_hi"]
            c = max(conc, b["c_lo"])
            return round((b["i_hi"] - b["i_lo"]) / span * (c - b["c_lo"]) + b["i_lo"])
    return bands[-1]["i_hi"]  # above the top band: cap at the maximum index


def category(aqi: int) -> str:
    for limit, name in CATEGORY_BANDS:
        if aqi <= limit:
            return name
    return "Severe"


def overall_aqi(values: dict[str, float]) -> dict | None:
    """
    values: {"pm25": 45.0, "pm10": 120.0}
    Overall AQI is the maximum sub-index (CPCB rule).
    """
    table = load_thresholds()["cpcb"]
    subs = {
        p: sub_index(v, table[p])
        for p, v in values.items()
        if p in table and v is not None and v >= 0
    }
    if not subs:
        return None
    dominant = max(subs, key=subs.get)
    return {"aqi": subs[dominant], "dominant": dominant, "sub_indices": subs}