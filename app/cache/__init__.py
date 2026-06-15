"""
Caching layer for the University Management System.
Implements TTL-based in-memory caching for frequently accessed data.
"""
import functools
import hashlib
import json
import logging
import time
from threading import Lock
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class CacheEntry:
    """Holds a cached value with its expiry timestamp."""

    def __init__(self, value: Any, ttl: int):
        self.value = value
        self.expires_at = time.monotonic() + ttl
        self.created_at = time.monotonic()
        self.hit_count = 0

    @property
    def is_expired(self) -> bool:
        return time.monotonic() > self.expires_at

    @property
    def age_seconds(self) -> float:
        return time.monotonic() - self.created_at


class TTLCache:
    """
    Thread-safe TTL cache with LRU eviction and cache statistics.
    Supports per-key TTL and namespace-based invalidation.
    """

    def __init__(self, default_ttl: int = 300, max_size: int = 512):
        self._store: dict[str, CacheEntry] = {}
        self._lock = Lock()
        self.default_ttl = default_ttl
        self.max_size = max_size
        self._stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "evictions": 0,
            "invalidations": 0,
        }

    # ------------------------------------------------------------------
    # Core operations
    # ------------------------------------------------------------------

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._stats["misses"] += 1
                logger.debug("CACHE MISS: %s", key)
                return None
            if entry.is_expired:
                del self._store[key]
                self._stats["misses"] += 1
                logger.debug("CACHE EXPIRED: %s", key)
                return None
            entry.hit_count += 1
            self._stats["hits"] += 1
            logger.debug("CACHE HIT: %s (hits=%d)", key, entry.hit_count)
            return entry.value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        ttl = ttl if ttl is not None else self.default_ttl
        with self._lock:
            if len(self._store) >= self.max_size and key not in self._store:
                self._evict_expired()
                if len(self._store) >= self.max_size:
                    self._evict_oldest()
            self._store[key] = CacheEntry(value, ttl)
            self._stats["sets"] += 1
            logger.debug("CACHE SET: %s (ttl=%ds)", key, ttl)

    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._store:
                del self._store[key]
                self._stats["invalidations"] += 1
                logger.debug("CACHE DELETE: %s", key)
                return True
            return False

    def invalidate_prefix(self, prefix: str) -> int:
        """Remove all keys that start with the given prefix."""
        with self._lock:
            keys_to_delete = [k for k in self._store if k.startswith(prefix)]
            for key in keys_to_delete:
                del self._store[key]
            self._stats["invalidations"] += len(keys_to_delete)
            if keys_to_delete:
                logger.debug(
                    "CACHE INVALIDATE prefix='%s' (%d keys)", prefix, len(keys_to_delete)
                )
            return len(keys_to_delete)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            logger.info("Cache cleared")

    # ------------------------------------------------------------------
    # Eviction helpers
    # ------------------------------------------------------------------

    def _evict_expired(self) -> int:
        expired = [k for k, v in self._store.items() if v.is_expired]
        for k in expired:
            del self._store[k]
        self._stats["evictions"] += len(expired)
        return len(expired)

    def _evict_oldest(self) -> None:
        if not self._store:
            return
        oldest_key = min(self._store, key=lambda k: self._store[k].created_at)
        del self._store[oldest_key]
        self._stats["evictions"] += 1

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def stats(self) -> dict:
        with self._lock:
            total = self._stats["hits"] + self._stats["misses"]
            hit_rate = (self._stats["hits"] / total * 100) if total > 0 else 0.0
            return {
                **self._stats,
                "size": len(self._store),
                "hit_rate_pct": round(hit_rate, 2),
            }

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._store)

    def list_keys(self) -> list[str]:
        with self._lock:
            return [k for k, v in self._store.items() if not v.is_expired]


# ---------------------------------------------------------------------------
# Singleton cache instances for the application
# ---------------------------------------------------------------------------

# Courses change rarely → long TTL
courses_cache = TTLCache(default_ttl=600, max_size=256)

# Grades change more often → shorter TTL
grades_cache = TTLCache(default_ttl=120, max_size=512)

# Students / teachers → medium TTL
students_cache = TTLCache(default_ttl=300, max_size=512)


# ---------------------------------------------------------------------------
# Decorator helper
# ---------------------------------------------------------------------------

def make_cache_key(prefix: str, *args, **kwargs) -> str:
    """Build a deterministic cache key from prefix + arguments."""
    payload = json.dumps({"args": args, "kwargs": kwargs}, sort_keys=True, default=str)
    digest = hashlib.md5(payload.encode()).hexdigest()[:12]
    return f"{prefix}:{digest}"


def cached(cache: TTLCache, prefix: str, ttl: Optional[int] = None):
    """
    Decorator that caches the return value of a function.

    Usage::

        @cached(courses_cache, prefix="all_courses", ttl=600)
        def get_all_courses(db, page=1):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Skip 'db' (first positional arg) from key computation
            key = make_cache_key(prefix, *args[1:], **kwargs)
            cached_value = cache.get(key)
            if cached_value is not None:
                return cached_value
            result = func(*args, **kwargs)
            cache.set(key, result, ttl=ttl)
            return result
        return wrapper
    return decorator
