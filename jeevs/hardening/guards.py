"""Runtime hardening primitives.

Small, composable guards that make long-running operation safe: a concurrency
limiter that sheds load instead of unbounded fan-out, an honest timeout, a
bounded retry with exponential backoff that gives up truthfully, a token
bucket for rate limiting, and a circuit breaker that fails fast (and recovers)
when a dependency is unhealthy. None of these hides a failure — they bound it
and report it.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


class LoadShed(RuntimeError):
    """Raised when a concurrency guard is at capacity and sheds the request."""


class TimeoutExceeded(RuntimeError):
    """Raised when an operation exceeds its deadline."""


class RetriesExhausted(RuntimeError):
    """Raised when every retry attempt failed; carries the last error."""

    def __init__(self, attempts: int, last: BaseException) -> None:
        super().__init__(f"all {attempts} attempts failed: {last!r}")
        self.attempts = attempts
        self.last = last


class CircuitOpen(RuntimeError):
    """Raised when a circuit breaker is open and short-circuits the call."""


class ConcurrencyGuard:
    """Bounds concurrent operations. ``acquire`` waits for a slot; ``try_enter``
    sheds load immediately when full (backpressure, not unbounded queueing)."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        self._limit = limit
        self._active = 0
        self._sem = asyncio.Semaphore(limit)

    @property
    def active(self) -> int:
        return self._active

    @property
    def available(self) -> int:
        return self._limit - self._active

    def try_enter(self) -> _GuardSlot:
        if self._active >= self._limit:
            raise LoadShed(f"at capacity ({self._limit}); shedding load")
        return _GuardSlot(self, wait=False)

    def enter(self) -> _GuardSlot:
        return _GuardSlot(self, wait=True)


class _GuardSlot:
    def __init__(self, guard: ConcurrencyGuard, *, wait: bool) -> None:
        self._guard = guard
        self._wait = wait

    async def __aenter__(self) -> _GuardSlot:
        if self._wait:
            await self._guard._sem.acquire()
        else:
            # try_enter already reserved conceptually; take the slot now.
            await self._guard._sem.acquire()
        self._guard._active += 1
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._guard._active -= 1
        self._guard._sem.release()


async def with_timeout(awaitable: Awaitable[T], seconds: float) -> T:
    """Await ``awaitable`` with a hard deadline, raising TimeoutExceeded."""
    try:
        return await asyncio.wait_for(awaitable, timeout=seconds)
    except TimeoutError as exc:
        raise TimeoutExceeded(f"operation exceeded {seconds}s") from exc


async def retry_async(
    fn: Callable[[], Awaitable[T]], *, attempts: int = 3,
    base_delay: float = 0.0, factor: float = 2.0,
    retry_on: type[BaseException] | tuple[type[BaseException], ...] = Exception,
) -> T:
    """Call ``fn`` up to ``attempts`` times with exponential backoff.

    Retries only ``retry_on`` errors; anything else propagates immediately.
    On exhaustion raises RetriesExhausted carrying the last error — the
    failure is never swallowed."""
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    last: BaseException | None = None
    for attempt in range(attempts):
        try:
            return await fn()
        except retry_on as exc:
            last = exc
            if attempt + 1 < attempts and base_delay > 0:
                await asyncio.sleep(base_delay * (factor ** attempt))
    assert last is not None
    raise RetriesExhausted(attempts, last)


class TokenBucket:
    """A monotonic-clock token bucket for rate limiting."""

    def __init__(self, rate: float, capacity: float,
                 *, clock: Callable[[], float] = time.monotonic) -> None:
        if rate <= 0 or capacity <= 0:
            raise ValueError("rate and capacity must be positive")
        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._clock = clock
        self._last = clock()

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._last
        self._last = now
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)

    def take(self, tokens: float = 1.0) -> bool:
        """Consume ``tokens`` if available. Returns False without consuming
        when the bucket is short — the caller decides how to back off."""
        self._refill()
        if self._tokens >= tokens:
            self._tokens -= tokens
            return True
        return False

    @property
    def tokens(self) -> float:
        self._refill()
        return self._tokens


@dataclass
class CircuitBreaker:
    """Fails fast when a dependency is unhealthy, then probes for recovery.

    After ``threshold`` consecutive failures the circuit opens and calls
    short-circuit with CircuitOpen for ``reset_timeout`` seconds; the next call
    after that is a half-open probe that closes the circuit on success or
    reopens it on failure."""

    threshold: int = 5
    reset_timeout: float = 30.0
    clock: Callable[[], float] = time.monotonic
    _failures: int = 0
    _opened_at: float | None = None

    @property
    def opened(self) -> bool:
        if self._opened_at is None:
            return False
        # Once the cooldown elapses the circuit is half-open (allow a probe).
        return self.clock() - self._opened_at < self.reset_timeout

    async def call(self, fn: Callable[[], Awaitable[T]]) -> T:
        if self.opened:
            raise CircuitOpen("circuit is open; failing fast")
        try:
            result = await fn()
        except Exception:
            self._failures += 1
            if self._failures >= self.threshold:
                self._opened_at = self.clock()
            raise
        self._failures = 0
        self._opened_at = None
        return result
