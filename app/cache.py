import time


class TTLCache:
    """Small in-memory cache. Good enough for a single-process prototype."""

    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._store: dict = {}

    def get(self, key):
        item = self._store.get(key)
        if item is None:
            return None
        expires_at, value = item
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key, value) -> None:
        self._store[key] = (time.monotonic() + self.ttl, value)