import asyncio
import time


class RequestBudget:
    """Keeps request rate under a target per minute and counts 429s."""

    def __init__(self, per_minute: int = 40):
        self.min_interval = 60.0 / per_minute
        self._last = 0.0
        self._lock = asyncio.Lock()
        self.http_calls = 0
        self.rate_limited_429 = 0

    async def wait_turn(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._last + self.min_interval - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.monotonic()
            self.http_calls += 1

    def record_429(self) -> None:
        self.rate_limited_429 += 1