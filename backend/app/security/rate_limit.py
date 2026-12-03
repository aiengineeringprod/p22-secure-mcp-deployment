"""Token-bucket rate limiting per client address. Runs before token validation so anonymous floods are cut early.

State is in-process. With several replicas the limit is per replica, which is documented in ADR 0003.
"""

import threading
import time

from .stage import Decision


class TokenBucket:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.capacity = float(per_minute)
        self.refill_per_second = per_minute / 60.0
        self.clock = clock
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        with self._lock:
            now = self.clock()
            tokens, last = self._state.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_second)
            if tokens >= 1.0:
                self._state[key] = (tokens - 1.0, now)
                return True, 0
            self._state[key] = (tokens, now)
            wait = (1.0 - tokens) / self.refill_per_second
            return False, max(1, int(wait) + 1)


def check_rate(bucket: TokenBucket, client_key: str) -> tuple[Decision, int]:
    allowed, retry_after = bucket.take(client_key)
    if allowed:
        return Decision.allow("rate", "Within the per-client request budget"), 0
    return Decision.deny("rate", "RATE_LIMITED", 429, "Per-client request budget exhausted"), retry_after
