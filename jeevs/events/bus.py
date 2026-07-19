"""In-process asynchronous event bus.

This is the Phase 1 reference transport: a single-process, asyncio-native
publish/subscribe bus. The :class:`EventBus` API is the contract; a
distributed transport (e.g. Redis streams) can replace the implementation in a
later phase without touching any subscriber code.

Delivery semantics:

- **At-most-once, in-process.** Durability comes from the event log (the
  metrics/audit sink subscribes to ``*``), not from the bus itself.
- **Isolation.** A raising subscriber is logged and skipped; it can never
  break the emitter or other subscribers.
- **Ordering.** Subscribers for one event run sequentially in registration
  order; distinct events may interleave.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable

from jeevs.events.types import Event

logger = logging.getLogger("jeevs.events")

# Subscribers may be sync (fast, non-blocking work only) or async.
Subscriber = Callable[[Event], None] | Callable[[Event], Awaitable[None]]


def _matches(pattern: str, name: str) -> bool:
    """Match an event name against a subscription pattern.

    Patterns are exact names (``workflow.step.completed``), a namespace
    wildcard (``workflow.*`` — any event under the prefix), or the global
    wildcard ``*``.
    """
    if pattern == "*" or pattern == name:
        return True
    if pattern.endswith(".*"):
        return name.startswith(pattern[:-1])
    return False


class EventBus:
    """Asyncio publish/subscribe hub for :class:`Event` instances."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscriber]] = defaultdict(list)
        self._lock = asyncio.Lock()

    def subscribe(self, pattern: str, subscriber: Subscriber) -> Callable[[], None]:
        """Register ``subscriber`` for events matching ``pattern``.

        Returns an unsubscribe callable so extensions can cleanly detach on
        unload (the plugin system requires this for hot unload).
        """
        self._subscribers[pattern].append(subscriber)

        def unsubscribe() -> None:
            # Unsubscribing twice is harmless: already removed is fine.
            with contextlib.suppress(ValueError):
                self._subscribers[pattern].remove(subscriber)

        return unsubscribe

    async def publish(self, event: Event) -> int:
        """Deliver ``event`` to every matching subscriber.

        Returns the number of subscribers that received the event. Subscriber
        exceptions are logged with the event id and swallowed — an event
        consumer must never be able to fail the producer's action.
        """
        delivered = 0
        for pattern, subscribers in list(self._subscribers.items()):
            if not _matches(pattern, event.name):
                continue
            for subscriber in list(subscribers):
                try:
                    result = subscriber(event)
                    if inspect.isawaitable(result):
                        await result
                    delivered += 1
                except Exception:
                    logger.exception(
                        "subscriber %r failed for event %s (%s)",
                        subscriber,
                        event.name,
                        event.event_id,
                    )
        return delivered

    def publish_soon(self, event: Event) -> None:
        """Fire-and-forget publish from synchronous code paths.

        Schedules delivery on the running loop. Use only where awaiting is
        impossible (e.g. inside a sync hook); prefer ``await publish(...)``.
        """
        asyncio.get_running_loop().create_task(self.publish(event))
