from datetime import datetime, timedelta, timezone

from app.aggregate import city_aqi

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def rd(station, param, value, minutes_ago=5, name=None, valid_hours=16, min_hours_required=16):
    return {
        "station_id": station,
        "station_name": name or f"Station {station}",
        "parameter": param,
        "value": value,
        "valid_hours": valid_hours,
        "min_hours_required": min_hours_required,
        "utc": (NOW - timedelta(minutes=minutes_ago)).isoformat(),
    }


def test_per_pollutant_city_sub_index_is_median():
    # PM2.5 values giving sub-indices:
    #   60 -> 100 (Satisfactory upper bound)
    #   67 -> 100 + (100/29)*(67-61) = 120.69 -> 121
    #   73 -> 100 + (100/29)*(73-61) = 141.38 -> 141
    readings = [
        rd(1, "pm25", 60),
        rd(2, "pm25", 67),
        rd(3, "pm25", 73),
    ]
    res = city_aqi(readings, NOW)
    assert res is not None
    assert res["sub_indices"] == {"pm25": 121}
    assert res["aqi"] is None
    assert res["aqi_label"] == "overall_not_calculable"


def test_single_station_pollutant_appears_in_city_sub_indices():
    readings = [
        rd(1, "pm25", 60),  # 100
        rd(2, "pm25", 60),  # 100
        rd(1, "no2", 80),   # 100 (only station 1 reports no2)
        rd(2, "o3", 100, valid_hours=6, min_hours_required=6),  # 100 (only station 2 reports o3)
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["sub_indices"] == {"no2": 100, "o3": 100, "pm25": 100}
    assert res["aqi"] == 100
    assert res["aqi_label"] == "cpcb_method"


def test_overall_aqi_is_max_city_sub_index_when_gate_passes():
    readings = [
        rd(1, "pm25", 45),  # 74
        rd(1, "no2", 280),  # 300
        rd(1, "o3", 100, valid_hours=6, min_hours_required=6),  # 100
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["aqi_label"] == "cpcb_method"
    assert res["aqi"] == 300
    assert res["dominant_pollutant"] == "no2"
    assert res["sub_indices"] == {"no2": 300, "o3": 100, "pm25": 74}


def test_fewer_than_3_pollutants_returns_aqi_none():
    only_pm25 = city_aqi([rd(1, "pm25", 45)], NOW, min_stations=1)
    assert only_pm25 is not None
    assert only_pm25["aqi"] is None
    assert only_pm25["aqi_label"] == "overall_not_calculable"
    assert only_pm25["sub_indices"] == {"pm25": 74}

    pm25_no2 = city_aqi([rd(1, "pm25", 45), rd(1, "no2", 80)], NOW, min_stations=1)
    assert pm25_no2 is not None
    assert pm25_no2["aqi"] is None
    assert pm25_no2["aqi_label"] == "overall_not_calculable"
    assert pm25_no2["sub_indices"] == {"no2": 100, "pm25": 74}


def test_pm25_and_pm10_only_returns_aqi_none():
    res = city_aqi([rd(1, "pm25", 45), rd(1, "pm10", 100)], NOW, min_stations=1)
    assert res is not None
    assert res["aqi"] is None
    assert res["aqi_label"] == "overall_not_calculable"
    assert set(res["sub_indices"]) == {"pm10", "pm25"}


def test_three_pollutants_without_pm_returns_aqi_none():
    readings = [
        rd(1, "no2", 80),
        rd(1, "so2", 40),
        rd(1, "o3", 100, valid_hours=6, min_hours_required=6),
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["aqi"] is None
    assert res["aqi_label"] == "overall_not_calculable"


def test_stations_used_counts_contributing_stations():
    readings = [
        rd(1, "pm25", 45, minutes_ago=300),
        rd(2, "pm25", 60, minutes_ago=30),
        rd(3, "pm25", 45, valid_hours=15, min_hours_required=16),  # excluded
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["stations_used"] == 2
    assert res["oldest_valid_reading_utc"] == (NOW - timedelta(minutes=300)).isoformat()
    assert res["newest_valid_reading_utc"] == (NOW - timedelta(minutes=30)).isoformat()


def test_readings_without_valid_hours_metadata_are_excluded():
    bad = {
        "station_id": 1,
        "station_name": "NoMeta",
        "parameter": "pm25",
        "value": 45,
        "utc": NOW.isoformat(),
    }
    assert city_aqi([bad], NOW, min_stations=1) is None


def test_realtime_aggregation_skips_pb():
    pb_only = [rd(1, "pb", 3.6)]
    assert city_aqi(pb_only, NOW, min_stations=1) is None

    res = city_aqi([rd(1, "pm25", 45), rd(1, "pb", 3.6)], NOW, min_stations=1)
    assert res is not None
    assert res["pollutants_used"] == ["pm25"]
    assert res["exceeds_scale"] is False
