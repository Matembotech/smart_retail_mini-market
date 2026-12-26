"""Sliding-window rate limiter for login and sensitive endpoints (SDD §13.2).

Provides two implementations:

* ``login_rate_limiter`` — a single-process in-memory sliding-window limiter
  used by the login route. Backward-compatible with existing code and tests.
* ``RateLimiter`` — a unified limiter that delegates to Redis when configured
  (production multi-worker) and falls back to in-memory otherwise. Available
  via ``get_rate_limiter()`` from ``app.core.rate_limiting``.
"""

import threading
import time
from collections import defaultdict, deque

from app.core.config import Settings, get_settings


class SlidingWindowRateLimiter:
    """Single-process sliding-window rate limiter."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def is_allowed(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            return len(bucket) < self.max_attempts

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


class _LoginRateLimiter:
    """Module-level login rate limiter.

    Maintains a ``SlidingWindowRateLimiter`` per distinct settings
    (max_attempts, window_seconds). Settings are read from the ``settings``
    argument when provided, otherwise from ``get_settings()``. This lets the
    login route pass the (possibly overridden) settings from
    ``Depends(get_settings)``, while tests can call methods without arguments
    and still affect the currently active backend.
    """

    def __init__(self) -> None:
        self._backends: dict[tuple[int, int], SlidingWindowRateLimiter] = {}
        self._lock = threading.Lock()

    def _backend_for_settings(self, settings: Settings) -> SlidingWindowRateLimiter:
        key = (settings.login_rate_limit_max_attempts, settings.login_rate_limit_window_seconds)
        with self._lock:
            backend = self._backends.get(key)
            if backend is None:
                backend = SlidingWindowRateLimiter(
                    max_attempts=settings.login_rate_limit_max_attempts,
                    window_seconds=settings.login_rate_limit_window_seconds,
                )
                self._backends[key] = backend
            return backend

    def _current_settings(self) -> Settings:
        return get_settings()

    def is_allowed(self, key: str, settings: Settings | None = None) -> bool:
        cfg = settings or self._current_settings()
        return self._backend_for_settings(cfg).is_allowed(key)

    def record_failure(self, key: str, settings: Settings | None = None) -> None:
        cfg = settings or self._current_settings()
        self._backend_for_settings(cfg).record_failure(key)

    def reset(self, key: str, settings: Settings | None = None) -> None:
        cfg = settings or self._current_settings()
        self._backend_for_settings(cfg).reset(key)

    def clear_all(self) -> None:
        with self._lock:
            for backend in self._backends.values():
                backend.clear_all()


login_rate_limiter: _LoginRateLimiter = _LoginRateLimiter()
