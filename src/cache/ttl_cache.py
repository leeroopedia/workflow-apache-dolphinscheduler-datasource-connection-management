"""
TTL-based cache with removal listener.

Provides a thread-safe cache with time-to-live expiration and a callback
for graceful cleanup of evicted entries. This mirrors the Guava Cache
used in DolphinScheduler's DataSourceClientProvider.

Key features matching Guava Cache behavior:
- expireAfterAccess: Entries expire after a period of no access
- maximumSize: Cache size is bounded
- removalListener: Callback on eviction for resource cleanup
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Generic, Optional, TypeVar

logger = logging.getLogger(__name__)

V = TypeVar("V")


class TTLCache(Generic[V]):
    """Thread-safe cache with TTL expiration and removal listener.

    Entries expire after a configurable period since their last access.
    When entries are evicted (by TTL or size limit), the removal listener
    is called to allow graceful cleanup.

    Mirrors: Guava Cache<String, PooledDataSourceClient> in DataSourceClientProvider.java

    Args:
        max_size: Maximum number of entries in the cache.
        ttl_seconds: Time-to-live in seconds (expire after last access).
        on_removal: Optional callback(key, value) invoked when entries are evicted.
    """

    def __init__(
        self,
        max_size: int = 100,
        ttl_seconds: int = 86400,
        on_removal: Optional[Callable[[str, V], None]] = None,
    ) -> None:
        self._max_size = max_size
        self._ttl_seconds = ttl_seconds
        self._on_removal = on_removal
        self._data: dict[str, tuple[V, float]] = {}  # key -> (value, last_access_time)
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[V]:
        """Retrieve a value from the cache, refreshing its TTL.

        Args:
            key: Cache key.

        Returns:
            The cached value, or None if not found or expired.
        """
        with self._lock:
            self._evict_expired()
            entry = self._data.get(key)
            if entry is None:
                return None
            value, _ = entry
            # Refresh access time (expire-after-access behavior)
            self._data[key] = (value, time.monotonic())
            return value

    def put(self, key: str, value: V) -> None:
        """Add or update a cache entry.

        If the cache is at maximum size, the oldest entry is evicted.

        Args:
            key: Cache key.
            value: Value to cache.
        """
        with self._lock:
            self._evict_expired()

            # If key already exists, remove old entry
            if key in self._data:
                old_value, _ = self._data.pop(key)
                self._notify_removal(key, old_value)

            # Evict oldest if at capacity
            while len(self._data) >= self._max_size:
                oldest_key = min(self._data, key=lambda k: self._data[k][1])
                old_value, _ = self._data.pop(oldest_key)
                self._notify_removal(oldest_key, old_value)

            self._data[key] = (value, time.monotonic())

    def remove(self, key: str) -> Optional[V]:
        """Remove and return a cache entry.

        Args:
            key: Cache key to remove.

        Returns:
            The removed value, or None if not found.
        """
        with self._lock:
            entry = self._data.pop(key, None)
            if entry is not None:
                value, _ = entry
                self._notify_removal(key, value)
                return value
            return None

    def clear(self) -> None:
        """Remove all entries, notifying the removal listener for each."""
        with self._lock:
            for key, (value, _) in list(self._data.items()):
                self._notify_removal(key, value)
            self._data.clear()

    def size(self) -> int:
        """Return the number of entries in the cache."""
        with self._lock:
            self._evict_expired()
            return len(self._data)

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache size, max size, and TTL configuration.
        """
        with self._lock:
            self._evict_expired()
            return {
                "size": len(self._data),
                "max_size": self._max_size,
                "ttl_seconds": self._ttl_seconds,
                "keys": list(self._data.keys()),
            }

    def _evict_expired(self) -> None:
        """Remove entries that have exceeded their TTL.

        Must be called while holding self._lock.
        """
        now = time.monotonic()
        expired_keys = [
            key
            for key, (_, last_access) in self._data.items()
            if now - last_access > self._ttl_seconds
        ]
        for key in expired_keys:
            value, _ = self._data.pop(key)
            self._notify_removal(key, value)

    def _notify_removal(self, key: str, value: V) -> None:
        """Invoke the removal listener if configured.

        Args:
            key: Cache key of the removed entry.
            value: Value of the removed entry.
        """
        if self._on_removal is not None:
            try:
                self._on_removal(key, value)
            except Exception:
                logger.error(
                    "Error in cache removal listener for key: %s",
                    key[:50],
                    exc_info=True,
                )
