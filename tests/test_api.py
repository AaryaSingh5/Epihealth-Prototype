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

    async def fake_aq(lat, lon, radius_m=25000, max_stations=14, now=None):
        calls["aq"] += 1
        return _fresh_readings(), {
            "stations_found": 3,
            "stations_failed": 0,
            "radius_m": radius_m,
            "http_calls": 4,
            "rate_limited_429": 1,
        }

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
    assert body["air"]["aqi"] is None
    assert body["aqi_label"] == "overall_not_calculable"
    assert body["pollutants_used"] == ["pm25"]
    assert body["air"]["http_calls"] == 4
    assert body["air"]["rate_limited_429"] == 1
    assert body["air"]["stations_used"] == 3
    assert body["status"]["label"] is not None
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

    async def fake_aq_fail(lat, lon, radius_m=25000, max_stations=14, now=None):
        calls["aq"] += 1
        return [], {
            "stations_found": 4,
            "stations_failed": 4,
            "radius_m": radius_m,
            "http_calls": 5,
            "rate_limited_429": 0,
        }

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
    assert body["status"]["label"] is not None
    assert len(body["errors"]) == 1

    # Should retry OpenAQ because total failure was not cached
    client.get("/zone-status?lat=23.02&lon=72.57")
    assert calls["aq"] == 2


def test_both_sources_failing_returns_503(monkeypatch):
    _clear_caches()

    async def fake_aq_err(lat, lon, radius_m=25000, max_stations=14, now=None):
        raise RuntimeError("OPENAQ_API_KEY is not set")

    async def fake_wx_err(lat, lon):
        import httpx
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(openaq, "fetch_hourly_readings", fake_aq_err)
    monkeypatch.setattr(weather, "fetch_weather", fake_wx_err)

    r = client.get("/zone-status")
    assert r.status_code == 503


def test_partial_station_failure_reported_and_cached(monkeypatch):
    _clear_caches()
    calls = {"aq": 0}

    async def fake_aq_partial(lat, lon, radius_m=25000, max_stations=14, now=None):
        calls["aq"] += 1
        return _fresh_readings(), {
            "stations_found": 5,
            "stations_failed": 2,
            "radius_m": radius_m,
            "http_calls": 6,
            "rate_limited_429": 0,
        }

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

    r2 = client.get("/zone-status?lat=23.0225&lon=72.5714")
    assert r2.status_code == 200
    assert r2.json()["cache"]["air"] is True
    assert calls["aq"] == 1
