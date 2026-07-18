"""Hardening guards and verification of the existing systems' guarantees.

The first half tests the new guards directly. The second half is *verification*
— it proves the guarantees the existing systems already make (queue
backpressure, quotas, cache expiry, and deadlock-free concurrent claiming)
actually hold, which is what "enterprise hardening" of a finished architecture
means: strengthen and prove, don't rewrite.
"""

from __future__ import annotations

import asyncio

import pytest

from jeevs.hardening import (
    CircuitBreaker,
    CircuitOpen,
    ConcurrencyGuard,
    LoadShed,
    RetriesExhausted,
    TimeoutExceeded,
    TokenBucket,
    retry_async,
    with_timeout,
)

# -- concurrency guard -------------------------------------------------------

async def test_concurrency_guard_sheds_load_when_full() -> None:
    guard = ConcurrencyGuard(2)
    async with guard.enter(), guard.enter():
        assert guard.active == 2
        assert guard.available == 0
        with pytest.raises(LoadShed):
            guard.try_enter()
    assert guard.active == 0


async def test_concurrency_guard_serializes_beyond_limit() -> None:
    guard = ConcurrencyGuard(1)
    order: list[str] = []

    async def worker(name: str) -> None:
        async with guard.enter():
            order.append(f"{name}-in")
            await asyncio.sleep(0.01)
            order.append(f"{name}-out")

    await asyncio.gather(worker("a"), worker("b"))
    # With a limit of 1, the two critical sections never interleave.
    assert order in (
        ["a-in", "a-out", "b-in", "b-out"],
        ["b-in", "b-out", "a-in", "a-out"],
    )


def test_concurrency_guard_rejects_bad_limit() -> None:
    with pytest.raises(ValueError):
        ConcurrencyGuard(0)


# -- timeout -----------------------------------------------------------------

async def test_with_timeout_raises_on_slow_op() -> None:
    async def slow() -> int:
        await asyncio.sleep(1)
        return 1

    with pytest.raises(TimeoutExceeded):
        await with_timeout(slow(), 0.01)


async def test_with_timeout_returns_fast_result() -> None:
    async def fast() -> int:
        return 42

    assert await with_timeout(fast(), 1.0) == 42


# -- retry -------------------------------------------------------------------

async def test_retry_succeeds_after_transient_failures() -> None:
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    assert await retry_async(flaky, attempts=5) == "ok"
    assert calls["n"] == 3


async def test_retry_exhausts_and_reports_last_error() -> None:
    async def always_fail() -> None:
        raise RuntimeError("permanent")

    with pytest.raises(RetriesExhausted) as info:
        await retry_async(always_fail, attempts=3)
    assert info.value.attempts == 3
    assert isinstance(info.value.last, RuntimeError)


async def test_retry_does_not_swallow_unlisted_errors() -> None:
    async def boom() -> None:
        raise KeyError("not retryable")

    with pytest.raises(KeyError):
        await retry_async(boom, attempts=3, retry_on=ValueError)


# -- token bucket ------------------------------------------------------------

def test_token_bucket_limits_and_refills() -> None:
    clock = {"t": 0.0}
    bucket = TokenBucket(rate=1.0, capacity=2.0, clock=lambda: clock["t"])
    assert bucket.take() is True
    assert bucket.take() is True
    assert bucket.take() is False        # empty
    clock["t"] = 1.0                       # one second → one token
    assert bucket.take() is True
    assert bucket.take() is False


# -- circuit breaker ---------------------------------------------------------

async def test_circuit_opens_after_threshold_and_recovers() -> None:
    clock = {"t": 0.0}
    breaker = CircuitBreaker(threshold=2, reset_timeout=5.0,
                             clock=lambda: clock["t"])

    async def fail() -> None:
        raise RuntimeError("boom")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await breaker.call(fail)
    # Now open: calls fail fast without invoking fn.
    with pytest.raises(CircuitOpen):
        await breaker.call(fail)

    clock["t"] = 6.0                        # cooldown elapsed → half-open

    async def ok() -> str:
        return "recovered"

    assert await breaker.call(ok) == "recovered"
    assert not breaker.opened


# -- verification of existing systems ---------------------------------------

async def test_queue_backpressure_rejects_when_full() -> None:
    from jeevs.distributed import DistributedQueue, QueueError
    from jeevs.persistence import InMemoryKeyValueStore

    queue = DistributedQueue(InMemoryKeyValueStore(), max_depth=2)
    await queue.enqueue({"n": 1})
    await queue.enqueue({"n": 2})
    with pytest.raises(QueueError):
        await queue.enqueue({"n": 3})       # backpressure


async def test_quota_refuses_over_limit_without_consuming() -> None:
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.security import QuotaEnforcer

    quota = QuotaEnforcer(InMemoryKeyValueStore())
    quota.set_limit("api", limit=2, window_seconds=60)
    assert (await quota.check("api", "user")).allowed
    assert (await quota.check("api", "user")).allowed
    refused = await quota.check("api", "user")
    assert not refused.allowed
    # A refused call must not have consumed budget beyond the limit.
    usage = await quota.usage("api", "user")
    assert usage <= 2


async def test_distributed_cache_expires_entries() -> None:
    import time

    from jeevs.distributed import DistributedCache
    from jeevs.persistence import InMemoryKeyValueStore

    base = time.time()
    cache = DistributedCache(InMemoryKeyValueStore(), default_ttl_seconds=60)
    await cache.set("k", {"v": 1})
    assert await cache.get("k", now=base) == {"v": 1}
    assert await cache.get("k", now=base + 120) is None   # past the 60s TTL


async def test_concurrent_claims_are_deadlock_free_and_exclusive() -> None:
    """Many workers claiming at once never deadlock and never double-claim."""
    from jeevs.distributed import DistributedQueue
    from jeevs.persistence import InMemoryKeyValueStore

    queue = DistributedQueue(InMemoryKeyValueStore())
    for n in range(20):
        await queue.enqueue({"n": n})

    async def claim_all(worker: str) -> list[str]:
        claimed = []
        while True:
            task = await asyncio.wait_for(queue.claim(worker), timeout=2.0)
            if task is None:
                return claimed
            claimed.append(task.task_id)

    results = await asyncio.gather(*[claim_all(f"w{i}") for i in range(5)])
    all_claimed = [tid for r in results for tid in r]
    assert len(all_claimed) == 20
    assert len(set(all_claimed)) == 20      # no task claimed twice
