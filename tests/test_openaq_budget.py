import asyncio

import httpx
import pytest

from app import openaq
from app.ratelimit import RequestBudget


def _make_budget_no_wait() -> RequestBudget:
    budget = RequestBudget(per_minute=1000)

    async def noop_wait_turn():
        budget.http_calls += 1

    budget.wait_turn = noop_wait_turn  # type: ignore[method-assign]
    return budget


def test_get_with_budget_200_makes_one_call():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"ok": True})

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/ping")

    resp = asyncio.run(run())
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert calls == 1
    assert budget.http_calls == 1
    assert budget.rate_limited_429 == 0


def test_get_with_budget_429_retry_after_2(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float):
        sleeps.append(seconds)

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"results": []})

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/test")

    resp = asyncio.run(run())
    assert resp.status_code == 200
    assert sleeps == [2.0]
    assert budget.rate_limited_429 == 1
    assert budget.http_calls == 2


def test_get_with_budget_429_exponential_backoff_no_retry_after(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float):
        sleeps.append(seconds)

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/test")

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(run())

    assert sleeps == [5.0, 10.0, 20.0]
    assert budget.http_calls == 4
    assert budget.rate_limited_429 == 4


def test_get_with_budget_four_429s_raises_after_max_retries(monkeypatch):
    async def fake_sleep(seconds: float):
        pass

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429)

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/test")

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        asyncio.run(run())

    assert exc_info.value.response.status_code == 429
    assert attempts == openaq.MAX_RETRIES_429 + 1 == 4
    assert budget.http_calls == 4
    assert budget.rate_limited_429 == 4


def test_get_with_budget_non_429_raises_immediately(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float):
        sleeps.append(seconds)

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500)

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/test")

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        asyncio.run(run())

    assert exc_info.value.response.status_code == 500
    assert attempts == 1
    assert sleeps == []
    assert budget.rate_limited_429 == 0


def test_retry_after_above_60_is_capped_at_60(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float):
        sleeps.append(seconds)

    monkeypatch.setattr(openaq.asyncio, "sleep", fake_sleep)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "120"})
        return httpx.Response(200, json={})

    budget = _make_budget_no_wait()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test") as client:
            return await openaq.get_with_budget(client, budget, "/test")

    resp = asyncio.run(run())
    assert resp.status_code == 200
    assert sleeps == [60.0]
