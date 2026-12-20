from app.rules import build_status, heat_assessment

AHMEDABAD_HAP = {
    "yellow_above_c": 41.0,
    "orange_above_c": 43.0,
    "red_above_c": 44.9,
    "source": "test",
}


def _air(category="Good", low_confidence=False, stations_used=5, stale=0):
    return {
        "aqi": 40,
        "category": category,
        "stations_used": stations_used,
        "low_confidence": low_confidence,
        "stale_readings_dropped": stale,
    }


def _heat(today_max_c):
    return heat_assessment(today_max_c, AHMEDABAD_HAP)


def test_ahmedabad_hap_white_at_or_below_41():
    wx = {"temp_c": 34.0, "today_max_c": 41.0, "uv_index": 2.0, "humidity_pct": 30}
    res = build_status(_air("Good"), wx, _heat(wx["today_max_c"]))
    assert res["heat_alert"] is False
    assert res["heat_alert_level"] == "white"
    assert res["level"] == 0


def test_ahmedabad_hap_yellow_alert_from_forecast_max():
    wx = {"temp_c": 34.0, "today_max_c": 42.0, "uv_index": 2.0, "humidity_pct": 30}
    res = build_status(_air("Good"), wx, _heat(wx["today_max_c"]))
    assert res["heat_alert"] is True
    assert res["heat_alert_level"] == "yellow"
    assert res["level"] == 1
    assert any("Hot day advisory" in r for r in res["recommendations"])


def test_ahmedabad_hap_orange_alert():
    wx = {"temp_c": 43.5, "today_max_c": 43.5, "uv_index": 7.0, "humidity_pct": 25}
    res = build_status(_air("Satisfactory"), wx, _heat(wx["today_max_c"]))
    assert res["heat_alert"] is True
    assert res["heat_alert_level"] == "orange"
    assert res["level"] == 2
    assert any("ORS" in r for r in res["recommendations"])


def test_ahmedabad_hap_red_alert():
    wx = {"temp_c": 45.0, "today_max_c": 45.0, "uv_index": 10.0, "humidity_pct": 18}
    res = build_status(_air("Good"), wx, _heat(wx["today_max_c"]))
    assert res["heat_alert"] is True
    assert res["heat_alert_level"] == "red"
    assert res["level"] == 2
    assert any("Heat alert" in r for r in res["recommendations"])


def test_missing_air_gives_actionable_recommendation():
    wx = {"temp_c": 26.0, "today_max_c": 28.0, "uv_index": 2.0, "humidity_pct": 40}
    res = build_status(None, wx, _heat(wx["today_max_c"]))
    assert res["level"] == 1
    assert any("CPCB/SAFAR" in r for r in res["recommendations"])
    assert not any("No special precautions" in r for r in res["recommendations"])


def test_poor_air_triggers_avoid_and_food_recs():
    wx = {"temp_c": 25.0, "today_max_c": 27.0, "uv_index": 1.0, "humidity_pct": 50}
    res = build_status(_air("Poor", low_confidence=True, stations_used=1, stale=2), wx, _heat(wx["today_max_c"]))
    assert res["level"] == 2
    assert any("N95" in r for r in res["recommendations"])
    assert any("vitamin C" in r for r in res["recommendations"])
    assert len(res["notes"]) == 2


def test_moderate_air_and_high_uv():
    wx = {"temp_c": 31.0, "today_max_c": 33.0, "uv_index": 6.5, "humidity_pct": 40}
    res = build_status(_air("Moderate"), wx, _heat(wx["today_max_c"]))
    assert res["level"] == 1
    assert any("High UV" in r for r in res["recommendations"])
