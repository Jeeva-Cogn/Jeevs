"""The durable event log: capture, filter, replay, restart, isolation."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.autonomy import AutonomyEvents, EventLog, autonomy_event, category_of
from jeevs.autonomy.events import all_autonomy_events
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.persistence import SqliteKeyValueStore


@pytest.fixture
def kv(tmp_path):
    return SqliteKeyValueStore(tmp_path / "kv.db")


async def test_append_and_replay_in_order(kv) -> None:
    log = EventLog(kv)
    await log.append(autonomy_event(AutonomyEvents.PLAN_CREATED,
                                    payload={"tasks": 3}))
    await log.append(autonomy_event(AutonomyEvents.TASK_STARTED,
                                    payload={"task": "a"}))
    events = await log.replay()
    assert [e.name for e in events] == [AutonomyEvents.PLAN_CREATED,
                                        AutonomyEvents.TASK_STARTED]
    assert [e.sequence for e in events] == [1, 2]
    assert events[0].payload == {"tasks": 3}


async def test_capture_from_the_bus(kv) -> None:
    bus = EventBus()
    log = EventLog(kv)
    log.attach(bus)
    await bus.publish(autonomy_event(AutonomyEvents.TASK_COMPLETED,
                                     payload={"task": "a"},
                                     correlation_id="c-1"))
    await bus.publish(Event(CoreEvents.PLUGIN_LOADED, EventCategory.EXTENSION,
                            {"plugin": "git-tools"}))
    events = await log.replay()
    assert {e.name for e in events} == {AutonomyEvents.TASK_COMPLETED,
                                        CoreEvents.PLUGIN_LOADED}


async def test_filtering(kv) -> None:
    log = EventLog(kv)
    await log.append(autonomy_event(AutonomyEvents.TASK_STARTED,
                                    correlation_id="run-1"))
    await log.append(autonomy_event(AutonomyEvents.TASK_FAILED,
                                    correlation_id="run-1"))
    await log.append(autonomy_event(AutonomyEvents.TASK_STARTED,
                                    correlation_id="run-2"))

    by_name = await log.replay(name_pattern="autonomy.task.started")
    assert len(by_name) == 2
    glob = await log.replay(name_pattern="autonomy.task.*")
    assert len(glob) == 3
    by_corr = await log.correlation("run-1")
    assert [e.name for e in by_corr] == [AutonomyEvents.TASK_STARTED,
                                         AutonomyEvents.TASK_FAILED]


async def test_after_sequence_and_limit(kv) -> None:
    log = EventLog(kv)
    for i in range(5):
        await log.append(autonomy_event(AutonomyEvents.TASK_STARTED,
                                        payload={"i": i}))
    tail = await log.replay(after_sequence=3)
    assert [e.sequence for e in tail] == [4, 5]
    assert len(await log.replay(limit=2)) == 2


async def test_since_filter(kv) -> None:
    log = EventLog(kv)
    await log.append(autonomy_event(AutonomyEvents.TASK_STARTED))
    cutoff = datetime.now(UTC) + timedelta(seconds=1)
    events = await log.replay(since=cutoff)
    assert events == []


async def test_sequence_survives_restart(kv, tmp_path) -> None:
    log = EventLog(kv)
    await log.append(autonomy_event(AutonomyEvents.RUN_STARTED))
    await log.append(autonomy_event(AutonomyEvents.RUN_COMPLETED))
    assert await log.count() == 2

    # A fresh log over the same store continues the sequence.
    reopened = EventLog(SqliteKeyValueStore(tmp_path / "kv.db"))
    stored = await reopened.append(autonomy_event(AutonomyEvents.TASK_STARTED))
    assert stored.sequence == 3
    assert await reopened.count() == 3


async def test_a_storage_failure_never_fails_the_producer(kv) -> None:
    class BrokenKv:
        async def put(self, *a, **k):
            raise RuntimeError("disk full")
        async def get(self, *a, **k):
            return None
        async def keys(self, *a, **k):
            return []
        async def delete(self, *a, **k):
            return False

    bus = EventBus()
    log = EventLog(BrokenKv())
    log.attach(bus)
    # Publishing must succeed even though persistence raises.
    delivered = await bus.publish(autonomy_event(AutonomyEvents.TASK_STARTED))
    assert delivered == 1


def test_category_mapping_and_catalog() -> None:
    assert category_of(AutonomyEvents.PROVIDER_FAILURE) is EventCategory.RESOURCE
    assert category_of(AutonomyEvents.AUDIT_EVENT) is EventCategory.GOVERNANCE
    assert category_of(AutonomyEvents.TASK_STARTED) is EventCategory.WORKFLOW
    names = set(all_autonomy_events())
    assert AutonomyEvents.PLAN_CREATED in names
    assert all(n.startswith("autonomy.") for n in names)
