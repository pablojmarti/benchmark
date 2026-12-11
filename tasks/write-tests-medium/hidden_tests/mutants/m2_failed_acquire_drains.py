"""A token-bucket rate limiter."""

from __future__ import annotations

import time
from collections.abc import Callable


class TokenBucket:
    """A bucket that holds up to `capacity` tokens and refills continuously.

    capacity:        maximum number of tokens (an int, at least 1). The bucket starts full.
    refill_per_sec:  tokens added per second (a number greater than 0). Tokens are added
                     continuously (fractions count), but the bucket never holds more than
                     `capacity`.
    clock:           function returning the current time in seconds; defaults to
                     time.monotonic. Pass your own to control time.

    Raises ValueError if capacity < 1 or refill_per_sec <= 0.
    """

    def __init__(self, capacity: int, refill_per_sec: float, clock: Callable[[], float] = time.monotonic) -> None:
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        if refill_per_sec <= 0:
            raise ValueError("refill_per_sec must be positive")
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._clock = clock
        self._tokens = float(capacity)
        self._last = clock()

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._last
        if elapsed > 0:
            self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_per_sec)
            self._last = now

    def _check(self, n: int) -> None:
        if n < 1 or n > self.capacity:
            raise ValueError(f"n must be between 1 and capacity ({self.capacity})")

    def try_acquire(self, n: int = 1) -> bool:
        """Take n tokens if at least n are available right now and return True.

        Otherwise take nothing and return False. Raises ValueError if n < 1 or
        n > capacity (such a request could never succeed).
        """
        self._check(n)
        self._refill()
        if self._tokens >= n:
            self._tokens -= n
            return True
        self._tokens = 0.0
        return False

    def available(self) -> float:
        """Number of tokens available right now (may be fractional)."""
        self._refill()
        return self._tokens

    def wait_time(self, n: int = 1) -> float:
        """Seconds until n tokens will be available (0.0 if they are available now).

        Doesn't take any tokens. Raises ValueError like try_acquire.
        """
        self._check(n)
        self._refill()
        missing = n - self._tokens
        return 0.0 if missing <= 0 else missing / self.refill_per_sec
