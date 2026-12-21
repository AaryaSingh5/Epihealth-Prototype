from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import main, openaq, weather


client = TestClient(main.app)


def _fresh_readings():
    now_iso = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    return [
        {
            "station_id": i,
            "station_name": f"Ahm-{i}",
            "parameter": "pm25",
            "value": val,
            "valid_hours": 16,
            "min_hours_required": 16,
            "utc": now_iso,
        }
        for i, val in [(1, 35.0), (2, 55.0), (3, 75.0)]
    ]


def _clear_caches():
    main.aq_cache._store.clear()
    main.wx_cache._store.clear()


def test_health_and_cities_default_to_ahmedabad():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["default_city"] == "ahmedabad"

    c = client.get("/cities")
    assert c.status_code == 200
    assert c.json() == ["ahmedabad"]


def test_zone_status_validation_errors():
    assert client.get("/zone-status?lat=23.02").status_code == 400
    assert client.get("/zone-status?lon=72.57").status_code == 400
    assert client.get("/zone-status?lat=99&lon=72").status_code == 422
    assert client.get("/zone-status?city=atlantis").status_code == 404


def test_zone_status_default_ahmedabad_and_cache(monkeypatch):
    _clear_caches()
    calls = {"aq": 0, "wx": 0}

    async def fake_aq(lat, lon, radius_m=25000, max_stations=10, now=None):
        calls["aq"] += 1
        return _fresh_readings(), {"stations_found": 3, "stations_failed": 0, "radius_m": radius_m}

    async def fake_wx(lat, lon):
        calls["wx"] += 1
        return {
            "time": "2026-12-18T14:00",
            "temp_c": 42.0,
            "apparent_temp_c": 43.0,
            "humidity_pct": 25,
            "uv_index": 8.0,
            "today_max_c": 42.5,
            "today_uv_max": 8.5,
            "timezone": "Asia/Kolkata",
        }

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx)

    r1 = client.get("/zone-status")
    assert r1.status_code == 200
    body = r1.json()
    assert body["city"] == "ahmedabad"
    assert body["aqi_scale"] == "cpcb"
    assert body["aqi_label"] == "indicative"
    assert body["pollutants_used"] == ["pm25"]
    assert body["dominant_pollutant"] == "pm25"
    assert body["exceeds_scale"] is False
    assert body["air"]["stations_used"] == 3
    assert body["status"]["heat_alert_level"] == "yellow"
    assert body["cache"] == {"air": False, "weather": False}

    # Second call should serve from cache
    r2 = client.get("/zone-status")
    assert r2.status_code == 200
    assert r2.json()["cache"] == {"air": True, "weather": True}
    assert calls == {"aq": 1, "wx": 1}


def test_custom_coords_not_mislabeled_and_all_station_failure_not_cached(monkeypatch):
    _clear_caches()
    calls = {"aq": 0}

    async def fake_aq_fail(lat, lon, radius_m=25000, max_stations=10, now=None):
        calls["aq"] += 1
        return [], {"stations_found": 4, "stations_failed": 4, "radius_m": radius_m}

    async def fake_wx(lat, lon):
        return {
            "time": "2026-12-18T14:00",
            "temp_c": 26.0,
            "humidity_pct": 40,
            "uv_index": 2.0,
            "today_max_c": 28.0,
        }

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq_fail)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx)

    r1 = client.get("/zone-status?lat=23.02&lon=72.57")
    assert r1.status_code == 200
    body = r1.json()
    assert body["city"] == "custom"
    assert body["air"] is None
    assert body["aqi_label"] == "indicative"
    assert body["pollutants_used"] == []
    assert body["dominant_pollutant"] is None
    assert body["exceeds_scale"] is False
    assert len(body["errors"]) == 1

    # Should retry OpenAQ because total failure was not cached
    client.get("/zone-status?lat=23.02&lon=72.57")
    assert calls["aq"] == 2


def test_both_sources_failing_returns_503(monkeypatch):
    _clear_caches()

    async def fake_aq_err(lat, lon, radius_m=25000, max_stations=10, now=None):
        raise RuntimeError("OPENAQ_API_KEY is not set")

    async def fake_wx_err(lat, lon):
        import httpx
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq_err)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx_err)

    r = client.get("/zone-status")
    assert r.status_code == 503


def test_invalid_hour_readings_report_reason_and_are_not_cached(monkeypatch):
    _clear_caches()
    calls = {"aq": 0}
    old_iso = (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat()

    async def fake_aq_invalid(lat, lon, radius_m=25000, max_stations=10, now=None):
        calls["aq"] += 1
        return (
            [{
                "station_id": 1,
                "station_name": "Ahm-1",
                "parameter": "pm25",
                "value": 55.0,
                "valid_hours": 15,
                "min_hours_required": 16,
                "utc": old_iso,
            }],
            {"stations_found": 5, "stations_failed": 0, "radius_m": radius_m},
        )

    async def fake_wx(lat, lon):
        return {
            "time": "2026-12-19T22:30",
            "temp_c": 22.0,
            "humidity_pct": 33,
            "uv_index": 0.0,
            "today_max_c": 28.0,
        }

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq_invalid)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx)

    r1 = client.get("/zone-status?lat=23.0225&lon=72.5714")
    assert r1.status_code == 200
    body = r1.json()
    assert body["air"] is None
    assert len(body["errors"]) == 1
    assert "CPCB valid-hour requirements" in body["errors"][0]

    # Must retry OpenAQ on next request because invalid-hour data was not cached
    client.get("/zone-status?lat=23.0225&lon=72.5714")
    assert calls["aq"] == 2


def test_openaq_location_filtering_and_recency_sort():
    non_pm = {"id": 1, "sensors": [{"id": 11, "parameter": {"name": "no2"}}], "datetimeLast": {"utc": "2026-12-19T17:00:00Z"}}
    old_pm = {"id": 2, "sensors": [{"id": 22, "parameter": {"name": "pm25"}}], "datetimeLast": {"utc": "2026-12-10T00:00:00Z"}}
    fresh_pm = {"id": 3, "sensors": [{"id": 33, "parameter": {"name": "pm10"}}], "datetimeLast": {"utc": "2026-12-19T16:30:00Z"}}
    no_ts_pm = {"id": 4, "sensors": [{"id": 44, "parameter": {"name": "pm25"}}], "datetimeLast": None}

    assert openaq._location_has_pm(non_pm) is False
    assert openaq._location_has_pm(fresh_pm) is True

    pm_locs = [loc for loc in [non_pm, old_pm, no_ts_pm, fresh_pm] if openaq._location_has_pm(loc)]
    pm_locs.sort(key=openaq._location_last_ts, reverse=True)
    assert [loc["id"] for loc in pm_locs] == [3, 2, 4]


def test_partial_station_failure_reported_and_cached(monkeypatch):
    _clear_caches()
    calls = {"aq": 0}

    async def fake_aq_partial(lat, lon, radius_m=25000, max_stations=10, now=None):
        calls["aq"] += 1
        return _fresh_readings(), {"stations_found": 5, "stations_failed": 2, "radius_m": radius_m}

    async def fake_wx(lat, lon):
        return {
            "time": "2026-12-19T22:30",
            "temp_c": 22.0,
            "humidity_pct": 33,
            "uv_index": 0.0,
            "today_max_c": 28.0,
        }

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq_partial)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx)

    r1 = client.get("/zone-status?lat=23.0225&lon=72.5714")
    assert r1.status_code == 200
    body = r1.json()
    assert body["air"]["stations_used"] == 3
    assert any("2 of 5 stations failed to respond" in e for e in body["errors"])
    assert body["cache"]["air"] is False

    # Successful fresh readings from the remaining stations are still cached
    r2 = client.get("/zone-status?lat=23.0225&lon=72.5714")
    assert r2.status_code == 200
    assert r2.json()["cache"]["air"] is True
    assert calls["aq"] == 1
