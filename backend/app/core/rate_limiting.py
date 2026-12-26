"""Redis-backed sliding-window rate limiter with in-memory fallback (SDD §13.2).

Uses Redis when available (production with multiple workers) and falls back to
a single-process in-memory sliding window for development/test or when Redis is
unreachable. Both implementations share the same interface so callers don't need
to know which backend is active.
"""

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

import redis

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    reset_after_seconds: int


class _InMemoryRateLimiter:
    """Single-process sliding-window rate limiter (dev/test or Redis fallback)."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> RateLimitResult:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            remaining = max(0, self.max_attempts - len(bucket))
            allowed = len(bucket) < self.max_attempts
            reset_after = self.window_seconds
            return RateLimitResult(
                allowed=allowed,
                remaining=remaining,
                reset_after_seconds=reset_after,
            )

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            bucket.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._hits.clear()

    def _prune(self, key: str, now: float) -> deque[float]:
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket


class RedisRateLimiter:
    """Redis-backed sliding-window rate limiter for multi-worker production.

    Uses a Redis sorted set per rate-limit key where each member is a timestamp.
    On each check, expired entries are pruned, the remaining count is compared
    against the limit, and the current hit is recorded with a TTL equal to the
    window. All operations run in a single pipeline for atomicity.
    """

    def __init__(
        self,
        redis_client: redis.Redis,
        max_attempts: int = 5,
        window_seconds: int = 60,
    ) -> None:
        self._redis = redis_client
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds

    def check(self, key: str) -> RateLimitResult:
        now = time.time()
        window_start = now - self.window_seconds
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        pipe.zadd(key, {str(now): now})
        pipe.expire(key, self.window_seconds)
        results = pipe.execute()
        count = int(results[1])
        remaining = max(0, self.max_attempts - count)
        allowed = count < self.max_attempts
        return RateLimitResult(
            allowed=allowed,
            remaining=remaining,
            reset_after_seconds=self.window_seconds,
        )

    def record_failure(self, key: str) -> None:
        # The hit is already recorded by check(); this is a no-op for Redis
        # because we record every attempt (allowed or not) in check().
        return

    def reset(self, key: str) -> None:
        self._redis.delete(key)

    def clear_all(self) -> None:
        # Best-effort: flush only keys matching the rate-limit prefix pattern.
        # Avoid FLUSHALL to not wipe unrelated Redis data.
        for key in self._redis.scan_iter(match="ratelimit:*"):
            self._redis.delete(key)


class RateLimiter:
    """Unified rate limiter that delegates to Redis or in-memory backend.

    The backend is chosen lazily on first use: if Redis is configured and
    reachable, use it; otherwise fall back to the in-memory limiter.
    """

    def __init__(
        self,
        *,
        max_attempts: int = 5,
        window_seconds: int = 60,
        redis_url: str | None = None,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.redis_url = redis_url
        self._backend: _InMemoryRateLimiter | RedisRateLimiter | None = None
        self._lock = threading.Lock()

    def _backend_instance(self) -> _InMemoryRateLimiter | RedisRateLimiter:
        if self._backend is not None:
            return self._backend
        with self._lock:
            if self._backend is not None:
                return self._backend
            if self.redis_url:
                try:
                    client = redis.Redis.from_url(self.redis_url, decode_responses=True)
                    client.ping()
                    self._backend = RedisRateLimiter(
                        client, self.max_attempts, self.window_seconds
                    )
                except Exception:
                    # Redis unreachable; fall back to in-memory.
                    self._backend = _InMemoryRateLimiter(
                        self.max_attempts, self.window_seconds
                    )
            else:
                self._backend = _InMemoryRateLimiter(
                    self.max_attempts, self.window_seconds
                )
            return self._backend

    def check(self, key: str) -> RateLimitResult:
        return self._backend_instance().check(key)

    def is_allowed(self, key: str) -> bool:
        return self._backend_instance().check(key).allowed

    def record_failure(self, key: str) -> None:
        self._backend_instance().record_failure(key)

    def reset(self, key: str) -> None:
        self._backend_instance().reset(key)

    def clear_all(self) -> None:
        self._backend_instance().clear_all()


# Module-level default limiter used by auth routes. Configured from settings.
_default_limiter: RateLimiter | None = None
_default_lock = threading.Lock()


def get_rate_limiter(settings: Settings | None = None) -> RateLimiter:
    """Return the module-level rate limiter, initialised from settings."""
    global _default_limiter
    if _default_limiter is not None:
        return _default_limiter
    with _default_lock:
        if _default_limiter is not None:
            return _default_limiter
        cfg = settings or get_settings()
        _default_limiter = RateLimiter(
            max_attempts=cfg.login_rate_limit_max_attempts,
            window_seconds=cfg.login_rate_limit_window_seconds,
            redis_url=cfg.redis_url,
        )
        return _default_limiter
