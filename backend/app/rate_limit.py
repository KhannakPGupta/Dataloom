"""Lightweight in-memory sliding-window per-IP rate limiter (zero database required)."""

from collections import deque
import time


class InMemoryRateLimiter:
    """Protects the shared free-tier Gemini API key against abusive traffic."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 3600) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def check_and_record(self, client_key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if self.max_requests <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits.setdefault(client_key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - now))
            return False, retry_after

        bucket.append(now)

        # Keep memory bounded if many distinct IPs hit the server over time
        if len(self._hits) > 5000:
            stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
            for k in stale:
                self._hits.pop(k, None)

        return True, 0
