"""In-memory sliding window rate limiter for security endpoints.

Note:
    This in-memory implementation is designed for single-process development
    and testing environments. It is NOT a shared multi-worker production rate
    limiter. In a multi-worker production deployment (e.g. Uvicorn with multiple
    workers or multiple Kubernetes pods), a centralized, shared distributed store
    such as Redis must be used to enforce global rate limits.
"""

import threading
import time
from collections import defaultdict

from app.core.exceptions import AppException


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter with automated memory cleanup.

    Maintains request timestamp history per key within a sliding time window.
    Automatically purges expired keys during check intervals and provides
    explicit cleanup capability to bound memory consumption indefinitely.
    """

    def __init__(
        self,
        max_requests: int = 5,
        window_seconds: int = 60,
        cleanup_interval_seconds: float = 60.0,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.cleanup_interval_seconds = cleanup_interval_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()
        self._last_cleanup: float = time.monotonic()

    def check(
        self,
        key: str,
        max_requests: int | None = None,
        window_seconds: int | None = None,
    ) -> None:
        """Check if request is within rate limits; increments counter or raises 429.

        Also executes periodic memory maintenance to prune expired entries.
        """
        limit = max_requests if max_requests is not None else self.max_requests
        window = window_seconds if window_seconds is not None else self.window_seconds
        now = time.monotonic()

        with self._lock:
            # Periodic background cleanup of expired keys to prevent memory leak
            if (now - self._last_cleanup) >= self.cleanup_interval_seconds:
                self._cleanup_expired_locked(now, window)
                self._last_cleanup = now

            timestamps = self._requests[key]
            cutoff = now - window
            valid_timestamps = [t for t in timestamps if t > cutoff]

            if len(valid_timestamps) >= limit:
                self._requests[key] = valid_timestamps
                raise AppException(
                    message="Too many login attempts. Please try again later.",
                    code="RATE_LIMITED",
                    status_code=429,
                )

            valid_timestamps.append(now)
            self._requests[key] = valid_timestamps

    def cleanup_expired(self, window_seconds: int | None = None) -> int:
        """Explicitly purge all keys whose timestamps have fully elapsed.

        Returns the number of removed keys.
        """
        now = time.monotonic()
        with self._lock:
            removed = self._cleanup_expired_locked(now, window_seconds)
            self._last_cleanup = now
            return removed

    def _cleanup_expired_locked(self, now: float, window: int | None = None) -> int:
        """Internal helper to prune expired timestamps and keys while holding lock."""
        win = window if window is not None else self.window_seconds
        cutoff = now - win
        keys_to_remove: list[str] = []

        for key, timestamps in list(self._requests.items()):
            active = [t for t in timestamps if t > cutoff]
            if not active:
                keys_to_remove.append(key)
            else:
                self._requests[key] = active

        for key in keys_to_remove:
            self._requests.pop(key, None)

        return len(keys_to_remove)

    def reset(self, key: str | None = None) -> None:
        """Reset rate limit history for a specific key or all keys."""
        with self._lock:
            if key is not None:
                self._requests.pop(key, None)
            else:
                self._requests.clear()
            self._last_cleanup = time.monotonic()

    @property
    def key_count(self) -> int:
        """Return the count of currently tracked keys (thread-safe)."""
        with self._lock:
            return len(self._requests)


# Shared instance for authentication endpoints (5 attempts per 60 seconds per §18.2)
auth_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
