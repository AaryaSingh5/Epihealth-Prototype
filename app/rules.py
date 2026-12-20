AIR_FOOD = [
    "Eat vitamin C foods such as amla, oranges, guava, and lemon.",
    "Add antioxidant foods such as leafy greens, carrots, and berries.",
    "Drink warm water or herbal tea if your throat feels irritated.",
]

AIR_MODERATE_FOOD = [
    "Stay well hydrated and include vitamin C-rich fruits (amla, orange, guava) if sensitive to smog.",
]

HEAT_FOOD = [
    "Drink buttermilk (chaas), coconut water, or cucumber and watermelon.",
    "Use oral rehydration solution (ORS) if you are sweating heavily or working outdoors.",
    "Avoid heavy, spicy meals, caffeine, and sugary sodas during peak afternoon hours.",
]

LABELS = {0: "Safe", 1: "Caution", 2: "Avoid outdoor exposure"}


def heat_assessment(temp_c: float | None, cfg: dict) -> dict:
    """AMC HAP 2018 colour signal on the forecast daily maximum.
    Gaps between printed ranges (e.g. 43.05) go to the higher colour."""
    if temp_c is None:
        return {"level": "unknown", "alert": False, "source": cfg["source"]}
    if temp_c > cfg["red_above_c"]:
        level = "red"      # Extreme Heat Alert Day
    elif temp_c > cfg["orange_above_c"]:
        level = "orange"   # Heat Alert Day
    elif temp_c > cfg["yellow_above_c"]:
        level = "yellow"   # Hot Day Advisory
    else:
        level = "white"    # No Alert
    return {"level": level, "alert": level != "white", "source": cfg["source"]}


def build_status(air, wx, heat_info, uv_cfg: dict | None = None):
    uv_cfg = uv_cfg or {"high": 6, "very_high": 8}
    level = 0
    recs: list[str] = []
    notes: list[str] = []

    if air is None:
        level = max(level, 1)
        notes.append(
            "No fresh air-quality readings in the last 2 hours. "
            "Status is based on weather only."
        )
        recs.append(
            "Live AQI data is currently unavailable; check local CPCB/SAFAR advisories "
            "before prolonged outdoor exercise."
        )
    else:
        if air["low_confidence"]:
            notes.append(
                f"Only {air['stations_used']} station(s) had fresh data. "
                "Treat this reading as approximate."
            )
        if air.get("stale_readings_dropped"):
            notes.append(
                f"Dropped {air['stale_readings_dropped']} stale sensor reading(s) older than 2 hours."
            )
        cat = air["category"]
        if cat == "Moderate":
            level = max(level, 1)
            recs.append(
                "Sensitive groups (children, older adults, asthma) should "
                "limit prolonged outdoor exertion."
            )
            recs.extend(AIR_MODERATE_FOOD)
        elif cat in ("Poor", "Very Poor", "Severe"):
            level = max(level, 2)
            recs.append(
                "Avoid outdoor exercise and heavy-traffic corridors. "
                "Wear a well-fitted N95 mask outdoors."
            )
            recs.extend(AIR_FOOD)

    heat_level = heat_info["level"]
    if heat_level in ("orange", "red"):
        level = max(level, 2)
        recs.append("Heat alert: stay indoors at midday, drink water regularly, and check on elderly neighbours.")
        recs.extend(HEAT_FOOD)
    elif heat_level == "yellow":
        level = max(level, 1)
        recs.append("Hot day advisory: limit strenuous outdoor work in the afternoon and carry water.")
        recs.extend(HEAT_FOOD)

    if wx:
        cur_uv = wx.get("uv_index")
        if cur_uv is not None:
            if cur_uv >= uv_cfg["very_high"]:
                level = max(level, 1)
                recs.append(
                    f"Very high UV ({cur_uv}). Use SPF 30+ sunscreen, a hat, sunglasses, "
                    "and stay in shade between 11:00 and 16:00."
                )
            elif cur_uv >= uv_cfg["high"]:
                level = max(level, 1)
                recs.append(
                    f"High UV ({cur_uv}). Use SPF 30+ sunscreen and limit direct midday sun."
                )
        today_uv_max = wx.get("today_uv_max")
        if (
            today_uv_max is not None
            and (cur_uv is None or cur_uv < uv_cfg["high"])
            and today_uv_max >= uv_cfg["very_high"]
        ):
            notes.append(
                f"Peak UV today is forecast at {today_uv_max} (very high); plan shade/SPF 30+ for midday."
            )

        app_t = wx.get("apparent_temp_c")
        cur_t = wx.get("temp_c")
        if app_t is not None and cur_t is not None and app_t - cur_t >= 3.0 and cur_t >= 30:
            notes.append(
                f"Feels like {app_t} °C due to humidity ({wx.get('humidity_pct')}%)."
            )

    if not recs:
        recs.append("No special precautions needed right now.")

    return {
        "level": level,
        "label": LABELS[level],
        "heat_alert": heat_info["alert"],
        "heat_alert_level": heat_info["level"],
        "heat_alert_source": heat_info["source"],
        "recommendations": recs,
        "notes": notes,
    }
