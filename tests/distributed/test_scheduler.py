"""Scheduler: recurring/cron/delayed, deps, quotas, concurrency, backpressure."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.distributed import (
    DistributedQueue,
    Scheduler,
    SchedulerError,
)
from jeevs.persistence import SqliteKeyValueStore


@pytest.fixture
def kv(tmp_path):
    return SqliteKeyValueStore(tmp_path / "kv.db")


@pytest.fixture
def queue(kv):
    return DistributedQueue(kv)


@pytest.fixture
def scheduler(kv, queue):
    return Scheduler(kv, queue)


def at(h=12, mi=0, d=1) -> datetime:
    return datetime(2026, 1, d, h, mi, tzinfo=UTC)


# -- delayed / one-shot ---------------------------------------------------------

async def test_one_shot_runs_once_then_disables(scheduler, queue) -> None:
    await scheduler.schedule_once("j", at(12, 0), {"work": "x"})
    # Before its time: nothing.
    assert (await scheduler.tick(now=at(11, 59))).submitted == ()
    # At its time: submitted.
    report = await scheduler.tick(now=at(12, 0))
    assert report.submitted == ("j",)
    assert (await queue.pending())[0].payload["work"] == "x"
    # It disabled itself; a later tick does nothing.
    assert (await scheduler.tick(now=at(13, 0))).submitted == ()
    assert (await scheduler.get("j")).enabled is False


async def test_delayed_execution(scheduler) -> None:
    await scheduler.schedule_after("j", 300, {"work": "x"}, now=at(12, 0))
    assert (await scheduler.tick(now=at(12, 4))).submitted == ()
    assert (await scheduler.tick(now=at(12, 5))).submitted == ("j",)


# -- recurring ------------------------------------------------------------------

async def test_interval_reschedules(scheduler) -> None:
    await scheduler.schedule_interval("j", 60, {"work": "x"}, now=at(12, 0))
    assert (await scheduler.tick(now=at(12, 1))).submitted == ("j",)
    job = await scheduler.get("j")
    # Next run advanced by the interval.
    assert job.next_run == at(12, 2).isoformat()
    assert (await scheduler.tick(now=at(12, 1))).submitted == ()
    assert (await scheduler.tick(now=at(12, 2))).submitted == ("j",)


async def test_cron_recurring(scheduler) -> None:
    await scheduler.schedule_cron("j", "0 * * * *", {"work": "x"}, now=at(12, 30))
    # Next top-of-hour is 13:00.
    assert (await scheduler.tick(now=at(12, 59))).submitted == ()
    assert (await scheduler.tick(now=at(13, 0))).submitted == ("j",)


# -- priorities -----------------------------------------------------------------

async def test_priority_passed_to_queue(scheduler, queue) -> None:
    await scheduler.schedule_once("hi", at(12), {"n": "hi"}, priority=10)
    await scheduler.schedule_once("lo", at(12), {"n": "lo"}, priority=1)
    await scheduler.tick(now=at(12))
    # The queue orders by priority.
    first = await queue.claim("w")
    assert first.payload["n"] == "hi"


# -- dependencies ---------------------------------------------------------------

async def test_dependency_waits_for_predecessor(scheduler, queue) -> None:
    await scheduler.schedule_once("first", at(12), {"n": 1})
    await scheduler.schedule_once("second", at(12), {"n": 2},
                                  depends_on=("first",))
    report = await scheduler.tick(now=at(12))
    # first runs; second is deferred until first succeeds.
    assert "first" in report.submitted
    assert "second" not in report.submitted
    assert any("dependency" in reason for _, reason in report.deferred)

    # Complete first's task, then second becomes admissible.
    first_task = (await scheduler.get("first")).last_task_id
    await queue.claim("w")
    await queue.complete(first_task, {"ok": True})
    report2 = await scheduler.tick(now=at(12, 1))
    assert "second" in report2.submitted


# -- quotas ---------------------------------------------------------------------

async def test_quota_limits_runs_per_window(scheduler) -> None:
    start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    await scheduler.schedule_interval("j", 1, {"n": 1}, now=start,
                                      quota_per_window=2, quota_window_seconds=3600)
    # Three ticks a second apart; only two admitted within the hour window.
    submitted = 0
    for s in range(3):
        moment = start + timedelta(seconds=2 + s)
        r = await scheduler.tick(now=moment)
        submitted += len(r.submitted)
    assert submitted == 2


# -- concurrency ----------------------------------------------------------------

async def test_concurrency_limit(scheduler, queue) -> None:
    await scheduler.schedule_interval("j", 1, {"n": 1}, now=at(12, 0),
                                      max_concurrent=1)
    # First tick submits; the task stays in-flight (queued/claimed).
    assert (await scheduler.tick(
        now=datetime(2026, 1, 1, 12, 0, 2, tzinfo=UTC))).submitted == ("j",)
    # Next due tick is blocked because one instance is still in flight.
    later = datetime(2026, 1, 1, 12, 0, 4, tzinfo=UTC)
    report = await scheduler.tick(now=later)
    assert "j" not in report.submitted
    assert any("concurrency" in reason for _, reason in report.deferred)


# -- backpressure ---------------------------------------------------------------

async def test_backpressure_defers(kv) -> None:
    queue = DistributedQueue(kv, max_depth=1)
    scheduler = Scheduler(kv, queue)
    await queue.enqueue({"filler": True})       # queue now full
    await scheduler.schedule_once("j", at(12), {"n": 1})
    report = await scheduler.tick(now=at(12))
    assert "j" not in report.submitted
    assert any("backpressure" in reason for _, reason in report.deferred)


# -- management -----------------------------------------------------------------

async def test_cancel_and_disable(scheduler) -> None:
    await scheduler.schedule_interval("j", 60, {"n": 1}, now=at(12, 0))
    await scheduler.set_enabled("j", False)
    assert (await scheduler.tick(now=at(13, 0))).submitted == ()
    assert await scheduler.cancel("j") is True
    assert await scheduler.get("j") is None


async def test_unknown_option_rejected(scheduler) -> None:
    with pytest.raises(SchedulerError, match="unknown job options"):
        await scheduler.schedule_once("j", at(12), {}, nonsense=True)


async def test_durable_jobs_survive_reopen(tmp_path) -> None:
    path = tmp_path / "sched.db"
    q1 = DistributedQueue(SqliteKeyValueStore(path))
    s1 = Scheduler(SqliteKeyValueStore(path), q1)
    await s1.schedule_interval("j", 60, {"n": 1}, now=at(12, 0))
    # A fresh scheduler over the same store sees the persisted job.
    s2 = Scheduler(SqliteKeyValueStore(path), DistributedQueue(SqliteKeyValueStore(path)))
    assert (await s2.get("j")).trigger_kind == "interval"
