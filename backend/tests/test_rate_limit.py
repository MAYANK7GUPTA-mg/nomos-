"""Unit and concurrency tests for SlidingWindowRateLimiter."""

import concurrent.futures
import time

import pytest

from app.core.exceptions import AppException
from app.core.rate_limit import SlidingWindowRateLimiter


def test_rate_limiter_allows_up_to_max_requests() -> None:
    """Verify rate limiter allows exactly max_requests before blocking."""
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    key = "user:127.0.0.1:test@example.com"

    # First 3 attempts succeed
    for _ in range(3):
        limiter.check(key)

    # 4th attempt raises AppException 429
    with pytest.raises(AppException) as exc_info:
        limiter.check(key)

    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "RATE_LIMITED"


def test_rate_limiter_cleanup_expired_keys() -> None:
    """Verify expired entries are purged from internal dictionary memory."""
    # Use a very short window for deterministic expiration testing
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=1, cleanup_interval_seconds=1.0)
    key1 = "ip:user1"
    key2 = "ip:user2"

    limiter.check(key1)
    limiter.check(key2)
    assert limiter.key_count == 2

    # Wait for timestamps to elapse past window (1.05s)
    time.sleep(1.05)

    # Explicit cleanup should prune both expired keys
    pruned = limiter.cleanup_expired(window_seconds=1)
    assert pruned == 2
    assert limiter.key_count == 0


def test_rate_limiter_automatic_cleanup_during_check() -> None:
    """Verify periodic maintenance during check() prunes stale entries without explicit call."""
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=1, cleanup_interval_seconds=0.1)
    stale_key = "stale:user"
    active_key = "active:user"

    limiter.check(stale_key)
    assert limiter.key_count == 1

    # Wait for stale entry to expire
    time.sleep(1.05)

    # Calling check with a new active key should trigger periodic maintenance and purge stale_key
    limiter.check(active_key)
    assert limiter.key_count == 1  # Only active_key remains, stale_key was purged


def test_rate_limiter_reset_specific_and_all() -> None:
    """Verify reset removes targeted key or flushes entire store."""
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    limiter.check("key1")
    limiter.check("key2")
    assert limiter.key_count == 2

    limiter.reset("key1")
    assert limiter.key_count == 1

    limiter.reset()
    assert limiter.key_count == 0


def test_rate_limiter_concurrent_thread_safety() -> None:
    """Verify rate limiter operates reliably under concurrent multithreaded contention."""
    limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    key = "concurrent_target"
    num_threads = 10
    requests_per_thread = 10  # Total 100 requests (50 allowed, 50 blocked)

    allowed_count = 0
    blocked_count = 0

    def worker() -> list[bool]:
        results = []
        for _ in range(requests_per_thread):
            try:
                limiter.check(key)
                results.append(True)
            except AppException:
                results.append(False)
        return results

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(worker) for _ in range(num_threads)]
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            allowed_count += res.count(True)
            blocked_count += res.count(False)

    # Exactly 50 requests should be permitted, exactly 50 blocked
    assert allowed_count == 50
    assert blocked_count == 50
