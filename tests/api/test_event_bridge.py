"""EventStreamBridge: catch-up ring, live fan-out, drop-oldest, unsubscribe."""

from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.platform import EventStreamBridge


def make_event(name: str, correlation_id: str = "c-1") -> Event:
    return Event(name=name, category=EventCategory.LIFECYCLE,
                 payload={"detail": name}, correlation_id=correlation_id)


async def test_catchup_and_sequence_numbers() -> None:
    bus = EventBus()
    bridge = EventStreamBridge()
    bridge.attach(bus)
    await bus.publish(make_event(CoreEvents.DIRECTIVE_RECEIVED))
    await bus.publish(make_event(CoreEvents.PLAN_CREATED))

    recent = bridge.recent()
    assert [e.sequence for e in recent] == [1, 2]
    assert recent[0].name == CoreEvents.DIRECTIVE_RECEIVED
    assert recent[0].correlation_id == "c-1"
    # after_sequence filters to newer events only.
    assert [e.sequence for e in bridge.recent(after_sequence=1)] == [2]


async def test_live_fanout_to_subscriber_queue() -> None:
    bus = EventBus()
    bridge = EventStreamBridge()
    bridge.attach(bus)
    queue = bridge.subscribe()
    await bus.publish(make_event(CoreEvents.DIRECTIVE_RECEIVED))
    streamed = queue.get_nowait()
    assert streamed.name == CoreEvents.DIRECTIVE_RECEIVED
    assert streamed.as_dict()["payload"] == {"detail": CoreEvents.DIRECTIVE_RECEIVED}


async def test_slow_consumer_drops_oldest_never_blocks_bus() -> None:
    bus = EventBus()
    bridge = EventStreamBridge()
    bridge.attach(bus)
    queue = bridge.subscribe()
    # Fill past the per-consumer bound (200); the bus must never block.
    for i in range(260):
        await bus.publish(make_event(f"core.tick.{i}"))
    # Queue is capped; it holds at most its maxsize, keeping the newest.
    assert queue.qsize() <= 200
    drained = []
    while not queue.empty():
        drained.append(queue.get_nowait().sequence)
    # The most recent event is retained (drop-oldest, not drop-newest).
    assert max(drained) == 260


async def test_unsubscribe_stops_delivery() -> None:
    bus = EventBus()
    bridge = EventStreamBridge()
    bridge.attach(bus)
    queue = bridge.subscribe()
    bridge.unsubscribe(queue)
    await bus.publish(make_event(CoreEvents.DIRECTIVE_RECEIVED))
    assert queue.empty()


async def test_detach_stops_observation() -> None:
    bus = EventBus()
    bridge = EventStreamBridge()
    bridge.attach(bus)
    bridge.detach()
    await bus.publish(make_event(CoreEvents.DIRECTIVE_RECEIVED))
    assert bridge.recent() == []
