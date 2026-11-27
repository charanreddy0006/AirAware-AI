"""Thread-safe in-memory TTL cache for telemetry and AI responses."""

from threading import RLock
from typing import Generic, TypeVar

from cachetools import TTLCache

T = TypeVar("T")


class TTLStore(Generic[T]):
    """Bounded TTL cache wrapper with explicit key isolation and locking."""

    def __init__(self, maxsize: int = 256, ttl_seconds: int = 900) -> None:
        self._cache: TTLCache[str, T] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)
        self._lock = RLock()

    def get(self, key: str) -> T | None:
        """Retrieve a cached entry if present and unexpired."""
        with self._lock:
            return self._cache.get(key)

    def set(self, key: str, value: T) -> None:
        """Store a value under key for the configured TTL."""
        with self._lock:
            self._cache[key] = value

    def clear(self) -> None:
        """Clear all cached entries (primarily for tests)."""
        with self._lock:
            self._cache.clear()
