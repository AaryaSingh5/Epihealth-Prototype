from app.aqi import category, overall_aqi


def test_pm25_satisfactory_band():
    # 45 µg/m³ falls in the 31–60 band (AQI 51–100)
    res = overall_aqi({"pm25": 45})
    assert 70 <= res["aqi"] <= 80


def test_dominant_pollutant_is_max_subindex():
    # pm10 = 300 maps to exactly 250 in the 251–350 band
    res = overall_aqi({"pm25": 45, "pm10": 300})
    assert res["aqi"] == 250
    assert res["dominant"] == "pm10"


def test_float_between_integer_bands_clamps_cleanly():
    res = overall_aqi({"pm25": 30.5})
    assert res["aqi"] == 51


def test_above_top_band_caps_at_500():
    res = overall_aqi({"pm25": 900})
    assert res["aqi"] == 500


def test_negative_values_ignored():
    assert overall_aqi({"pm25": -5}) is None


def test_category_labels():
    assert category(20) == "Good"
    assert category(80) == "Satisfactory"
    assert category(150) == "Moderate"
    assert category(250) == "Poor"
    assert category(350) == "Very Poor"
    assert category(450) == "Severe"
