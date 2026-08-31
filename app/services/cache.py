"""In-memory TTL cache with request coalescing.

Coalescing matters more than the cache itself here: concurrent requests for the
same profile collapse into a single upstream fetch, so load-testing the endpoint
does not translate into parallel requests against LinkedIn.

Deliberately in-process. Redis would be the move for multi-instance deployment,
but it would add infrastructure without changing the behaviour being
demonstrated.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable

from app.config import CACHE_MAX_ENTRIES, CACHE_TTL_SECONDS


class TTLCache:
    def __init__(self, ttl: int = CACHE_TTL_SECONDS, max_entries: int = CACHE_MAX_ENTRIES):
        self.ttl = ttl
        self.max_entries = max_entries
        self._store: dict[str, tuple[float, Any]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._guard = asyncio.Lock()

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if len(self._store) >= self.max_entries:
            # Evict the soonest-to-expire entry; adequate for a bounded cache.
            oldest = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest, None)
        self._store[key] = (time.monotonic() + self.ttl, value)

    async def get_or_fetch(
        self, key: str, fetch: Callable[[], Awaitable[Any]]
    ) -> tuple[Any, bool]:
        """Return (value, was_cached), running `fetch` at most once per key."""
        hit = self.get(key)
        if hit is not None:
            return hit, True

        async with self._guard:
            lock = self._locks.setdefault(key, asyncio.Lock())

        async with lock:
            # Re-check: a concurrent caller may have populated it while we waited.
            hit = self.get(key)
            if hit is not None:
                return hit, True
            value = await fetch()
            self.set(key, value)

        async with self._guard:
            self._locks.pop(key, None)
        return value, False

    def clear(self) -> None:
        self._store.clear()


cache = TTLCache()
