from datetime import datetime, timedelta, timezone

from app.aggregate import city_aqi

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def rd(station, param, value, minutes_ago, name=None, valid_hours=16, min_hours_required=16):
    return {
        "station_id": station,
        "station_name": name or f"Station {station}",
        "parameter": param,
        "value": value,
        "valid_hours": valid_hours,
        "min_hours_required": min_hours_required,
        "utc": (NOW - timedelta(minutes=minutes_ago)).isoformat(),
    }


def test_station_with_16_valid_hours_used_even_if_newest_is_5h_old():
    readings = [
        rd(1, "pm25", 40, 300, valid_hours=16, min_hours_required=16),  # 5 hours old, 16 valid hours -> used
        rd(2, "pm25", 60, 30, valid_hours=18, min_hours_required=16),   # 30 min old, 18 valid hours -> used
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["stations_used"] == 2
    assert res["oldest_valid_reading_utc"] == (NOW - timedelta(minutes=300)).isoformat()
    assert res["newest_valid_reading_utc"] == (NOW - timedelta(minutes=30)).isoformat()


def test_short_hour_readings_rejected_by_validity_rule():
    readings = [
        rd(1, "pm25", 40, 5, valid_hours=15, min_hours_required=16),  # 15/24 -> rejected
        rd(1, "o3", 80, 5, valid_hours=5, min_hours_required=6),      # 5/8 -> rejected
        rd(1, "co", 1.5, 5, valid_hours=5, min_hours_required=6),     # 5/8 -> rejected
    ]
    assert city_aqi(readings, NOW, min_stations=1) is None


def test_o3_and_co_with_6_valid_hours_are_used():
    readings = [
        rd(1, "o3", 80, 180, valid_hours=6, min_hours_required=6),
        rd(1, "co", 1.5, 180, valid_hours=6, min_hours_required=6),
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res is not None
    assert res["pollutants_used"] == ["co", "o3"]


def test_city_value_is_median_not_nearest():
    readings = [
        rd(1, "pm25", 20, 5),      # AQI 33
        rd(2, "pm25", 40, 5),      # AQI 66
        rd(3, "pm25", 100, 5),     # AQI 231 (Section 3.5 I_LO' = 200)
    ]
    res = city_aqi(readings, NOW)
    assert res["aqi"] == 66
    assert res["stations_used"] == 3
    assert res["station_aqi_range"] == [33, 231]
    assert res["low_confidence"] is False
    assert len(res["stations"]) == 3


def test_low_confidence_with_few_stations():
    readings = [rd(1, "pm25", 40, 5), rd(2, "pm25", 40, 5)]
    res = city_aqi(readings, NOW, min_stations=3)
    assert res["low_confidence"] is True


def test_no_valid_data_returns_none():
    assert city_aqi([rd(1, "pm25", 40, 5, valid_hours=15, min_hours_required=16)], NOW) is None


def test_keeps_newest_reading_per_station_pollutant():
    readings = [
        rd(1, "pm25", 100, 60),   # older fresh
        rd(1, "pm25", 40, 5),     # newer fresh -> should win
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res["aqi"] == 66


def test_cpcb_method_gate_with_hour_validity():
    readings = [
        rd(1, "pm25", 45, 5, valid_hours=16, min_hours_required=16),
        rd(1, "no2", 50, 5, valid_hours=16, min_hours_required=16),
        rd(1, "o3", 80, 5, valid_hours=6, min_hours_required=6),
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res["aqi_label"] == "cpcb_method"
    assert res["pollutants_used"] == ["no2", "o3", "pm25"]


def test_realtime_aggregation_skips_pb():
    # Pb-only fixture returns None (cpcb_all.pb.realtime_available is false)
    pb_only = [rd(1, "pb", 3.6, 5, valid_hours=16, min_hours_required=16)]
    assert city_aqi(pb_only, NOW, min_stations=1) is None

    # Pb-included fixture with high Pb must not change AQI or pollutants_used
    with_pb = [
        rd(1, "pm25", 45, 5, valid_hours=16, min_hours_required=16),   # AQI 74
        rd(1, "pb", 3.6, 5, valid_hours=16, min_hours_required=16),    # would be 500 if included
    ]
    res = city_aqi(with_pb, NOW, min_stations=1)
    assert res is not None
    assert res["aqi"] == 74
    assert res["dominant_pollutant"] == "pm25"
    assert res["pollutants_used"] == ["pm25"]
    assert res["exceeds_scale"] is False


def test_per_station_aqi_then_median_across_three_stations():
    # Demonstrates per-station AQI -> median across stations (NOT per-pollutant median -> AQI):
    #   Station 1: pm25=30 (50), no2=280 (300) -> station AQI = 300 (no2)
    #   Station 2: pm25=120 (300), no2=40 (50) -> station AQI = 300 (pm25)
    #   Station 3: pm25=30 (50), no2=40 (50)   -> station AQI = 50
    # Per-station AQI median: median([50, 300, 300]) = 300.
    # (Per-pollutant median would give pm25=30 -> 50, no2=40 -> 50 => AQI 50.)
    readings = [
        rd(1, "pm25", 30, 5, valid_hours=16, min_hours_required=16),
        rd(1, "no2", 280, 5, valid_hours=16, min_hours_required=16),
        rd(2, "pm25", 120, 5, valid_hours=16, min_hours_required=16),
        rd(2, "no2", 40, 5, valid_hours=16, min_hours_required=16),
        rd(3, "pm25", 30, 5, valid_hours=16, min_hours_required=16),
        rd(3, "no2", 40, 5, valid_hours=16, min_hours_required=16),
    ]
    res = city_aqi(readings, NOW, min_stations=3)
    assert res is not None
    assert [s["aqi"] for s in res["stations"]] == [50, 300, 300]
    assert res["aqi"] == 300
    assert res["station_aqi_range"] == [50, 300]
