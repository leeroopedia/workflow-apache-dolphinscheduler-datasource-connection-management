"""Tests for TTL cache implementation."""

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cache.ttl_cache import TTLCache


class TestTTLCache:
    """Tests for TTLCache."""

    def test_put_and_get(self):
        cache: TTLCache[str] = TTLCache(max_size=10, ttl_seconds=60)
        cache.put("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_key(self):
        cache: TTLCache[str] = TTLCache(max_size=10, ttl_seconds=60)
        assert cache.get("missing") is None

    def test_max_size_eviction(self):
        evicted = []
        cache: TTLCache[str] = TTLCache(
            max_size=2,
            ttl_seconds=60,
            on_removal=lambda k, v: evicted.append((k, v)),
        )
        cache.put("a", "1")
        cache.put("b", "2")
        cache.put("c", "3")  # should evict "a"

        assert cache.size() == 2
        assert cache.get("a") is None
        assert cache.get("b") == "2"
        assert cache.get("c") == "3"
        assert ("a", "1") in evicted

    def test_ttl_expiration(self):
        evicted = []
        cache: TTLCache[str] = TTLCache(
            max_size=10,
            ttl_seconds=0.1,  # 100ms TTL
            on_removal=lambda k, v: evicted.append((k, v)),
        )
        cache.put("key1", "value1")
        assert cache.get("key1") == "value1"

        time.sleep(0.2)  # Wait for TTL to expire

        assert cache.get("key1") is None
        assert ("key1", "value1") in evicted

    def test_clear(self):
        evicted = []
        cache: TTLCache[str] = TTLCache(
            max_size=10,
            ttl_seconds=60,
            on_removal=lambda k, v: evicted.append((k, v)),
        )
        cache.put("a", "1")
        cache.put("b", "2")
        cache.clear()

        assert cache.size() == 0
        assert len(evicted) == 2

    def test_remove(self):
        cache: TTLCache[str] = TTLCache(max_size=10, ttl_seconds=60)
        cache.put("key1", "value1")
        removed = cache.remove("key1")
        assert removed == "value1"
        assert cache.get("key1") is None

    def test_remove_missing_key(self):
        cache: TTLCache[str] = TTLCache(max_size=10, ttl_seconds=60)
        assert cache.remove("missing") is None

    def test_put_overwrite(self):
        evicted = []
        cache: TTLCache[str] = TTLCache(
            max_size=10,
            ttl_seconds=60,
            on_removal=lambda k, v: evicted.append((k, v)),
        )
        cache.put("key1", "old")
        cache.put("key1", "new")
        assert cache.get("key1") == "new"
        assert ("key1", "old") in evicted

    def test_get_stats(self):
        cache: TTLCache[str] = TTLCache(max_size=5, ttl_seconds=120)
        cache.put("a", "1")
        cache.put("b", "2")
        stats = cache.get_stats()
        assert stats["size"] == 2
        assert stats["max_size"] == 5
        assert stats["ttl_seconds"] == 120
        assert set(stats["keys"]) == {"a", "b"}

    def test_access_refreshes_ttl(self):
        cache: TTLCache[str] = TTLCache(max_size=10, ttl_seconds=0.3)
        cache.put("key1", "value1")

        # Access at 100ms (refreshes TTL)
        time.sleep(0.1)
        assert cache.get("key1") == "value1"

        # Access at 200ms (refreshes TTL again)
        time.sleep(0.1)
        assert cache.get("key1") == "value1"

        # At 300ms from last access, should still be valid
        time.sleep(0.2)
        assert cache.get("key1") == "value1"
