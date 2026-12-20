from datetime import datetime, timedelta, timezone

from app.aggregate import city_aqi

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def rd(station, param, value, minutes_ago, name=None):
    return {
        "station_id": station,
        "station_name": name or f"Station {station}",
        "parameter": param,
        "value": value,
        "utc": (NOW - timedelta(minutes=minutes_ago)).isoformat(),
    }


def test_stale_station_is_ignored_and_counted():
    readings = [
        rd(1, "pm25", 40, 10),     # fresh
        rd(2, "pm25", 300, 600),   # 10 hours old, must be ignored
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res["stations_used"] == 1
    assert res["stale_readings_dropped"] == 1
    assert res["aqi"] == 66        # PM2.5 = 40 -> AQI 66
    assert res["dominant_pollutant"] == "pm25"


def test_city_value_is_median_not_nearest():
    readings = [
        rd(1, "pm25", 20, 5),      # AQI 33
        rd(2, "pm25", 40, 5),      # AQI 66
        rd(3, "pm25", 100, 5),     # AQI 232
    ]
    res = city_aqi(readings, NOW)
    assert res["aqi"] == 66
    assert res["stations_used"] == 3
    assert res["station_aqi_range"] == [33, 232]
    assert res["low_confidence"] is False
    assert len(res["stations"]) == 3


def test_low_confidence_with_few_stations():
    readings = [rd(1, "pm25", 40, 5), rd(2, "pm25", 40, 5)]
    res = city_aqi(readings, NOW, min_stations=3)
    assert res["low_confidence"] is True


def test_no_fresh_data_returns_none():
    assert city_aqi([rd(1, "pm25", 40, 999)], NOW) is None


def test_keeps_newest_reading_per_station_pollutant():
    readings = [
        rd(1, "pm25", 100, 60),   # older fresh
        rd(1, "pm25", 40, 5),     # newer fresh -> should win
    ]
    res = city_aqi(readings, NOW, min_stations=1)
    assert res["aqi"] == 66