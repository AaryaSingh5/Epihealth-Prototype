import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import openaq
from app.cache import TTLCache

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def _hours_payload(count: int, value: float = 40.0) -> list[dict]:
    items = []
    for i in range(count):
        ts = NOW - timedelta(hours=i)
        items.append({
            "value": value,
            "period": {
                "datetimeFrom": {"utc": (ts - timedelta(hours=1)).isoformat()},
                "datetimeTo": {"utc": ts.isoformat()},
            },
        })
    return items


def _loc(loc_id: int, minutes_ago: int, sensors: list[dict], name: str | None = None) -> dict:
    return {
        "id": loc_id,
        "name": name or f"Station-{loc_id}",
        "datetimeLast": {"utc": (NOW - timedelta(minutes=minutes_ago)).isoformat()},
        "sensors": sensors,
    }


def _sensor(sensor_id: int, param: str, unit: str = "µg/m³") -> dict:
    return {"id": sensor_id, "parameter": {"name": param, "units": unit}}


def _patch_mock_client(monkeypatch, handler):
    real_async_client = httpx.AsyncClient

    def fake_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(openaq.httpx, "AsyncClient", fake_async_client)


def test_station_selection_top_14_most_recent(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    # 20 PM locations: IDs 1..20 with minutes_ago = loc_id (1 is newest, 20 is oldest)
    locations = [_loc(i, i, [_sensor(100 + i, "pm25")]) for i in range(1, 21)]
    hour_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        hour_calls.append(request.url.path)
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    readings, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert meta["stations_found"] == 14
    assert meta["pm_stations_available"] == 20
    assert meta["total_locations_checked"] == 20
    assert len(hour_calls) == 14
    # Oldest 6 (15..20 -> sensors 115..120) must not be fetched
    assert "/v3/sensors/101/hours" in hour_calls
    assert "/v3/sensors/114/hours" in hour_calls
    assert "/v3/sensors/115/hours" not in hour_calls
    assert len(readings) == 14


def test_locations_without_pm_excluded(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [
        _loc(1, 1, [_sensor(101, "pm25")]),
        _loc(2, 2, [_sensor(102, "no2")]),
        _loc(3, 3, [_sensor(103, "pm10")]),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert meta["total_locations_checked"] == 3
    assert meta["pm_stations_available"] == 2
    assert meta["stations_found"] == 2


def test_unsupported_units_skipped_without_hours_call(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [
        _loc(
            1,
            1,
            [
                _sensor(101, "pm25", "µg/m³"),
                _sensor(102, "no2", "ppb"),
                _sensor(103, "co", "ppm"),
            ],
        )
    ]
    hour_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        hour_calls.append(request.url.path)
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert hour_calls == ["/v3/sensors/101/hours"]
    assert len(meta["skipped_units"]) == 2
    assert any("102" in s for s in meta["skipped_units"])
    assert any("103" in s for s in meta["skipped_units"])


def test_pb_sensor_skipped_when_realtime_unavailable(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [_loc(1, 1, [_sensor(101, "pm25", "µg/m³"), _sensor(102, "pb", "µg/m³")])]
    hour_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        hour_calls.append(request.url.path)
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert hour_calls == ["/v3/sensors/101/hours"]
    assert meta["sensors_queried"] == 1


def test_batching_pauses_between_batches(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    sleeps: list[float] = []

    async def fake_sleep(seconds: float):
        sleeps.append(seconds)

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    # 14 stations x 1 PM2.5 sensor = 14 jobs, BATCH_SIZE=6 -> 3 batches, 2 pauses
    locations = [_loc(i, i, [_sensor(100 + i, "pm25")]) for i in range(1, 15)]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=1_000_000)
    )

    assert meta["stations_found"] == 14
    batch_pauses = [s for s in sleeps if s == openaq.BATCH_PAUSE_S]
    assert len(batch_pauses) == 2


def test_cache_second_call_makes_zero_hours_calls(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [_loc(1, 1, [_sensor(101, "pm25"), _sensor(102, "pm10")])]
    hour_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hour_calls
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        hour_calls += 1
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta1 = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )
    assert hour_calls == 2
    assert meta1["sensors_cached"] == 0

    _, meta2 = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )
    assert hour_calls == 2
    assert meta2["sensors_cached"] == 2


def test_cache_stores_empty_200_responses(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [_loc(1, 1, [_sensor(101, "pm25")])]
    hour_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hour_calls
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        hour_calls += 1
        return httpx.Response(200, json={"results": []})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    asyncio.run(openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000))
    _, meta2 = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert hour_calls == 1
    assert meta2["sensors_cached"] == 1


def test_failed_sensor_500_station_failure_logic(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [
        _loc(1, 1, [_sensor(101, "pm25"), _sensor(102, "pm10")]),  # 101 fails, 102 succeeds -> station OK
        _loc(2, 2, [_sensor(201, "pm25")]),                        # 201 fails -> station failed
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        if request.url.path in ("/v3/sensors/101/hours", "/v3/sensors/201/hours"):
            return httpx.Response(500)
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=10_000)
    )

    assert meta["sensors_failed"] == 2
    assert meta["stations_failed"] == 1


def test_meta_contains_required_keys(monkeypatch):
    monkeypatch.setenv("OPENAQ_API_KEY", "test-key")
    locations = [_loc(1, 1, [_sensor(101, "pm25")])]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": locations})
        return httpx.Response(200, json={"results": _hours_payload(16, 40.0)})

    _patch_mock_client(monkeypatch, handler)
    cache = TTLCache(ttl_seconds=15 * 60)

    _, meta = asyncio.run(
        openaq.fetch_hourly_readings(23.0225, 72.5714, now=NOW, cache=cache, per_minute=40)
    )

    for key in (
        "http_calls",
        "rate_limited_429",
        "budget_per_minute",
        "sensors_queried",
        "sensors_cached",
        "sensors_failed",
        "skipped_units",
        "total_locations_checked",
        "pm_stations_available",
    ):
        assert key in meta
    assert meta["budget_per_minute"] == 40
    assert meta["http_calls"] == 2


def test_missing_api_key_raises_before_http_call(monkeypatch):
    monkeypatch.delenv("OPENAQ_API_KEY", raising=False)
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={"results": []})

    _patch_mock_client(monkeypatch, handler)

    with pytest.raises(RuntimeError, match="OPENAQ_API_KEY"):
        asyncio.run(openaq.fetch_hourly_readings(23.0225, 72.5714))

    assert called is False
