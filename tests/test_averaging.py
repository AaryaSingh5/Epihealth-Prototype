import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import averaging, openaq
from app.cache import TTLCache
from app.ratelimit import RequestBudget

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def _make_hours(count: int, value: float = 50.0, start_offset_hours: int = 0) -> list[dict]:
    items = []
    for i in range(count):
        ts = NOW - timedelta(hours=start_offset_hours + i)
        items.append({
            "value": value,
            "period": {
                "datetimeFrom": {"utc": (ts - timedelta(hours=1)).isoformat()},
                "datetimeTo": {"utc": ts.isoformat()},
            },
        })
    return items


@pytest.mark.parametrize("param", ["pm25", "pm10", "no2", "so2", "nh3", "pb"])
def test_24h_validity_rules(param):
    # Valid: exactly 16 hours in last 24h
    valid = averaging.compute_pollutant_mean(param, _make_hours(16, 40.0), NOW)
    assert valid is not None
    assert valid["valid_hours"] == 16
    assert valid["averaging_used"] == "24h"
    assert valid["value"] == 40.0

    # One hour short: 15 hours -> rejected
    assert averaging.compute_pollutant_mean(param, _make_hours(15, 40.0), NOW) is None

    # Empty -> rejected
    assert averaging.compute_pollutant_mean(param, [], NOW) is None


@pytest.mark.parametrize("param", ["o3", "co"])
def test_8h_validity_rules(param):
    # Valid: exactly 6 hours in last 8h (prototype assumption)
    valid = averaging.compute_pollutant_mean(param, _make_hours(6, 1.5), NOW)
    assert valid is not None
    assert valid["valid_hours"] == 6
    assert valid["averaging_used"] == "8h"
    assert valid["value"] == 1.5
    assert "prototype assumption" in valid["validity_rule_source"]

    # One hour short: 5 hours -> rejected
    assert averaging.compute_pollutant_mean(param, _make_hours(5, 1.5), NOW) is None

    # Empty -> rejected
    assert averaging.compute_pollutant_mean(param, [], NOW) is None


def test_o3_switches_to_latest_1h_above_208():
    # 5 hours at 210 + latest 1 hour at 250 -> 8h mean = 216.67 (> 208) -> uses latest 1h (250)
    hours = _make_hours(5, 210.0, start_offset_hours=1) + _make_hours(1, 250.0, start_offset_hours=0)
    res = averaging.compute_pollutant_mean("o3", hours, NOW)
    assert res is not None
    assert res["mean_value"] > 208
    assert res["averaging_used"] == "1h"
    assert res["value"] == 250.0

    # At or below 208 -> stays on 8h mean
    hours_eq = _make_hours(6, 208.0)
    res_eq = averaging.compute_pollutant_mean("o3", hours_eq, NOW)
    assert res_eq is not None
    assert res_eq["averaging_used"] == "8h"
    assert res_eq["value"] == 208.0


def test_ignores_old_negative_none_and_duplicate_hours():
    hours = _make_hours(15, 30.0)
    # Add 1 stale (25h ago), 1 None, 1 negative, and 1 duplicate of hour 0
    hours.extend(_make_hours(1, 999.0, start_offset_hours=25))
    hours.append({"value": None, "period": {"datetimeTo": {"utc": (NOW - timedelta(hours=16)).isoformat()}}})
    hours.append({"value": -5.0, "period": {"datetimeTo": {"utc": (NOW - timedelta(hours=17)).isoformat()}}})
    hours.extend(_make_hours(1, 35.0, start_offset_hours=0))
    # Still only 15 unique valid hours -> must be rejected
    assert averaging.compute_pollutant_mean("pm25", hours, NOW) is None


def test_sensor_hours_cache_15_min():
    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"results": _make_hours(16, 42.0)}

    class FakeClient:
        def __init__(self):
            self.calls = 0

        async def get(self, url, params=None):
            self.calls += 1
            return FakeResp()

    cache = TTLCache(ttl_seconds=15 * 60)
    budget = RequestBudget(per_minute=10_000)
    client = FakeClient()

    r1, cached1 = asyncio.run(openaq._fetch_sensor_hours(client, budget, 123, NOW, 24, cache))
    r2, cached2 = asyncio.run(openaq._fetch_sensor_hours(client, budget, 123, NOW, 24, cache))
    assert cached1 is False
    assert cached2 is True
    assert len(r1) == len(r2) == 16
    assert client.calls == 1
