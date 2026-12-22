import asyncio

from app import ratelimit


class FakeClock:
    def __init__(self, start: float = 100.0):
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_wait_turn_spaces_calls_by_min_interval(monkeypatch):
    clock = FakeClock(start=100.0)
    monkeypatch.setattr(ratelimit.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(ratelimit.asyncio, "sleep", clock.sleep)

    budget = ratelimit.RequestBudget(per_minute=40)  # min_interval = 1.5 s
    timestamps: list[float] = []

    async def run():
        for _ in range(3):
            await budget.wait_turn()
            timestamps.append(clock.monotonic())

    asyncio.run(run())

    assert len(timestamps) == 3
    assert timestamps[1] - timestamps[0] >= 1.5
    assert timestamps[2] - timestamps[1] >= 1.5
    assert clock.sleeps == [1.5, 1.5]


def test_http_calls_increments_once_per_wait_turn(monkeypatch):
    clock = FakeClock(start=100.0)
    monkeypatch.setattr(ratelimit.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(ratelimit.asyncio, "sleep", clock.sleep)

    budget = ratelimit.RequestBudget(per_minute=60)

    async def run():
        await budget.wait_turn()
        assert budget.http_calls == 1
        await budget.wait_turn()
        assert budget.http_calls == 2
        await budget.wait_turn()
        assert budget.http_calls == 3

    asyncio.run(run())
    assert budget.rate_limited_429 == 0


def test_record_429_increments_rate_limited_only():
    budget = ratelimit.RequestBudget(per_minute=40)
    budget.record_429()
    budget.record_429()
    assert budget.rate_limited_429 == 2
    assert budget.http_calls == 0


def test_concurrent_wait_turn_calls_are_serialised(monkeypatch):
    clock = FakeClock(start=100.0)
    monkeypatch.setattr(ratelimit.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(ratelimit.asyncio, "sleep", clock.sleep)

    budget = ratelimit.RequestBudget(per_minute=30)  # min_interval = 2.0 s
    timestamps: list[float] = []

    async def worker():
        await budget.wait_turn()
        timestamps.append(clock.monotonic())

    async def run():
        await asyncio.gather(*(worker() for _ in range(4)))

    asyncio.run(run())

    assert budget.http_calls == 4
    assert len(timestamps) == 4
    timestamps.sort()
    for a, b in zip(timestamps, timestamps[1:]):
        assert b - a >= 2.0
