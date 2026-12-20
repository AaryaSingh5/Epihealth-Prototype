from app.rules import heat_assessment

CFG = {"yellow_above_c": 41.0, "orange_above_c": 43.0, "red_above_c": 44.9, "source": "test"}


def test_white_up_to_41():
    assert heat_assessment(41.0, CFG)["level"] == "white"
    assert heat_assessment(28.9, CFG)["level"] == "white"


def test_yellow_band():
    assert heat_assessment(41.1, CFG)["level"] == "yellow"
    assert heat_assessment(43.0, CFG)["level"] == "yellow"


def test_orange_band():
    assert heat_assessment(43.1, CFG)["level"] == "orange"
    assert heat_assessment(44.9, CFG)["level"] == "orange"


def test_red_band():
    assert heat_assessment(45.0, CFG)["level"] == "red"


def test_gaps_go_to_higher_colour():
    assert heat_assessment(41.05, CFG)["level"] == "yellow"
    assert heat_assessment(43.05, CFG)["level"] == "orange"


def test_missing_forecast():
    assert heat_assessment(None, CFG)["level"] == "unknown"
