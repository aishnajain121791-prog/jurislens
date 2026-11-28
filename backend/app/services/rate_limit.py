"""In-memory sliding-window rate limiters for auth, upload, chat, and search endpoints."""

import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding window rate limiter."""

    def __init__(self, detail: str = "Rate limit exceeded. Please try again later.") -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._detail = detail

    def check_and_consume(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        detail: str | None = None,
    ) -> None:
        """Record an action or raise 429 if the sliding window limit is exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail or self._detail,
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (used in tests)."""
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = SlidingWindowRateLimiter(
    detail="Authentication rate limit exceeded. Please wait before trying again."
)
upload_rate_limiter = SlidingWindowRateLimiter(
    detail="Upload rate limit exceeded. Please wait before uploading again."
)
chat_rate_limiter = SlidingWindowRateLimiter(
    detail="Chat rate limit exceeded. Please wait before sending more queries."
)
search_rate_limiter = SlidingWindowRateLimiter(
    detail="Search rate limit exceeded. Please slow down search requests."
)


def reset_all_rate_limiters() -> None:
    """Reset all sliding-window buckets across endpoints (used by pytest fixtures)."""
    auth_rate_limiter.reset()
    upload_rate_limiter.reset()
    chat_rate_limiter.reset()
    search_rate_limiter.reset()
