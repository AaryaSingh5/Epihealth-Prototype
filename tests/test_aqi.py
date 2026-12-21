import logging

import pytest

from app.aqi import category, overall_aqi, pollutant_sub_index


def test_pm25_report_worked_example_ilo_minus_one():
    # CPCB 2014 Report Section 3.5 rule (I_LO' = I_LO - 1 when I_LO > 50, integer B_LO = 31):
    #   PM2.5 = 31 -> 50, PM2.5 = 45 -> 74, PM2.5 = 60 -> 100.
    # Note: the CPCB "About National AQI" sheet example omits the -1 adjustment
    # and gives 51 at 31, 75 at 45, and 100 at 60 (1-point difference).
    assert overall_aqi({"pm25": 31})["aqi"] == 50
    assert overall_aqi({"pm25": 45})["aqi"] == 74
    assert overall_aqi({"pm25": 60})["aqi"] == 100


def test_dominant_pollutant_is_max_subindex():
    # pm10 = 300 in Poor band (251-350 -> 201-300, I_LO' = 200):
    #   ((300 - 200) / (350 - 251)) * (300 - 251) + 200 = 249.49 -> 249
    res = overall_aqi({"pm25": 45, "pm10": 300})
    assert res["aqi"] == 249
    assert res["dominant"] == "pm10"
    assert res["dominant_pollutant"] == "pm10"


def test_float_between_integer_bands_rounds_half_up():
    # 30.5 rounds half-up to 31 -> Satisfactory lower bound (I_LO' = 50)
    res = overall_aqi({"pm25": 30.5})
    assert res["aqi"] == 50


def test_severe_above_lower_bound_caps_with_exceeds_scale(caplog):
    with caplog.at_level(logging.WARNING, logger="app.aqi"):
        res = overall_aqi({"pm25": 251})
    assert res["aqi"] == 500
    assert res["exceeds_scale"] is True
    assert any("exceeds_scale=true" in rec.message for rec in caplog.records)

    res_high = overall_aqi({"pm25": 900})
    assert res_high["aqi"] == 500
    assert res_high["exceeds_scale"] is True


def test_negative_values_ignored():
    assert overall_aqi({"pm25": -5}) is None


def test_category_labels():
    assert category(20) == "Good"
    assert category(80) == "Satisfactory"
    assert category(150) == "Moderate"
    assert category(250) == "Poor"
    assert category(350) == "Very Poor"
    assert category(450) == "Severe"


@pytest.mark.parametrize(
    "param,conc,expected_aqi,expected_exceeds",
    [
        # PM10 (Table 3.5 / 3.11)
        ("pm10", 0, 0, False),
        ("pm10", 50, 50, False),
        ("pm10", 51, 50, False),
        ("pm10", 100, 100, False),
        ("pm10", 101, 100, False),
        ("pm10", 250, 200, False),
        ("pm10", 251, 200, False),
        ("pm10", 350, 300, False),
        ("pm10", 351, 300, False),
        ("pm10", 430, 400, False),
        ("pm10", 431, 500, True),
        # PM2.5 (Table 3.6 / 3.11)
        ("pm25", 0, 0, False),
        ("pm25", 30, 50, False),
        ("pm25", 31, 50, False),
        ("pm25", 60, 100, False),
        ("pm25", 61, 100, False),
        ("pm25", 90, 200, False),
        ("pm25", 91, 200, False),
        ("pm25", 120, 300, False),
        ("pm25", 121, 300, False),
        ("pm25", 250, 400, False),
        ("pm25", 251, 500, True),
        # NO2 (Table 3.4 / 3.11)
        ("no2", 0, 0, False),
        ("no2", 40, 50, False),
        ("no2", 41, 50, False),
        ("no2", 80, 100, False),
        ("no2", 81, 100, False),
        ("no2", 180, 200, False),
        ("no2", 181, 200, False),
        ("no2", 280, 300, False),
        ("no2", 281, 300, False),
        ("no2", 400, 400, False),
        ("no2", 401, 500, True),
        # O3 (Table 3.8 / 3.11; 1-hr for >208)
        ("o3", 0, 0, False),
        ("o3", 50, 50, False),
        ("o3", 51, 50, False),
        ("o3", 100, 100, False),
        ("o3", 101, 100, False),
        ("o3", 168, 200, False),
        ("o3", 169, 200, False),
        ("o3", 208, 300, False),
        ("o3", 209, 300, False),
        ("o3", 748, 400, False),
        ("o3", 749, 500, True),
        # CO in mg/m³ (Table 3.3 / 3.11)
        ("co", 0.0, 0, False),
        ("co", 1.0, 50, False),
        ("co", 1.1, 50, False),
        ("co", 2.0, 100, False),
        ("co", 2.1, 100, False),
        ("co", 10.0, 200, False),
        ("co", 10.1, 200, False),
        ("co", 17.0, 300, False),
        ("co", 17.1, 300, False),
        ("co", 34.0, 400, False),
        ("co", 34.1, 500, True),
        # SO2 (Table 3.9 / 3.11)
        ("so2", 0, 0, False),
        ("so2", 40, 50, False),
        ("so2", 41, 50, False),
        ("so2", 80, 100, False),
        ("so2", 81, 100, False),
        ("so2", 380, 200, False),
        ("so2", 381, 200, False),
        ("so2", 800, 300, False),
        ("so2", 801, 300, False),
        ("so2", 1600, 400, False),
        ("so2", 1601, 500, True),
        # NH3 (Table 3.10 / 3.11)
        ("nh3", 0, 0, False),
        ("nh3", 200, 50, False),
        ("nh3", 201, 50, False),
        ("nh3", 400, 100, False),
        ("nh3", 401, 100, False),
        ("nh3", 800, 200, False),
        ("nh3", 801, 200, False),
        ("nh3", 1200, 300, False),
        ("nh3", 1201, 300, False),
        ("nh3", 1800, 400, False),
        ("nh3", 1801, 500, True),
        # Pb (Table 3.10 / 3.11; 1 decimal precision)
        ("pb", 0.0, 0, False),
        ("pb", 0.5, 50, False),
        ("pb", 0.55, 50, False),  # gap 0.5..0.6 rounds half-up to 0.6 -> I_LO' = 50
        ("pb", 0.6, 50, False),
        ("pb", 1.0, 100, False),
        ("pb", 1.1, 100, False),
        ("pb", 2.0, 200, False),
        ("pb", 2.1, 200, False),
        ("pb", 3.0, 300, False),
        ("pb", 3.1, 300, False),
        ("pb", 3.5, 400, False),
        ("pb", 3.6, 500, True),
    ],
)
def test_all_eight_pollutant_breakpoint_edges(param, conc, expected_aqi, expected_exceeds):
    detail = pollutant_sub_index(param, conc)
    assert detail is not None
    assert detail["aqi"] == expected_aqi
    assert detail["exceeds_scale"] is expected_exceeds


def test_cpcb_method_vs_indicative_gate():
    # 2 pollutants (even with PM) -> indicative
    two = overall_aqi({"pm25": 45, "no2": 50})
    assert two["aqi_label"] == "indicative"
    assert two["pollutants_used"] == ["no2", "pm25"]

    # 3 pollutants with 1 PM -> cpcb_method
    three_with_pm = overall_aqi({"pm25": 45, "no2": 50, "o3": 60})
    assert three_with_pm["aqi_label"] == "cpcb_method"
    assert three_with_pm["pollutants_used"] == ["no2", "o3", "pm25"]

    # 3 pollutants without PM -> indicative
    three_no_pm = overall_aqi({"no2": 50, "o3": 60, "so2": 20})
    assert three_no_pm["aqi_label"] == "indicative"
    assert three_no_pm["pollutants_used"] == ["no2", "o3", "so2"]

    # 3 pollutants with PM but one fails hour validity -> indicative
    three_invalid_hr = overall_aqi(
        {"pm25": 45, "no2": 50, "o3": 60},
        hour_validity={"pm25": True, "no2": True, "o3": False},
    )
    assert three_invalid_hr["aqi_label"] == "indicative"


def test_dominant_pollutant_selection_across_gases_and_pm():
    # no2 = 280 -> AQI 300; pm25 = 45 -> 74; co = 1.0 mg/m³ -> 50; o3 = 100 -> 100
    res = overall_aqi({"pm25": 45, "no2": 280, "co": 1.0, "o3": 100})
    assert res["aqi"] == 300
    assert res["dominant_pollutant"] == "no2"
    assert res["aqi_label"] == "cpcb_method"
