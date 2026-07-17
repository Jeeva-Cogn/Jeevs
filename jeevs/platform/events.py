"""Event stream bridge — the OS event bus, fanned out to API consumers.

Observation-only, exactly like the intelligence collector: the bridge
subscribes to the bus (a public seam), keeps a bounded ring of recent
events for catch-up reads, and fans live events out to per-consumer
asyncio queues for SSE/WebSocket streaming. A slow or dead consumer loses
*its own* events (bounded queue, drop-oldest) — it can never back-pressure
the OS, because an event consumer must never fail the producer's action.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.events import Event, EventBus

_RING_SIZE = 500
_QUEUE_SIZE = 200


@dataclass(frozen=True, slots=True)
class StreamedEvent:
    """JSON-safe projection of one OS event."""

    sequence: int
    name: str
    category: str
    payload: dict[str, Any]
    correlation_id: str | None
    received_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )

    def as_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "name": self.name,
            "category": self.category,
            "payload": self.payload,
            "correlation_id": self.correlation_id,
            "received_at": self.received_at,
        }


class EventStreamBridge:
    def __init__(self, *, pattern: str = "*") -> None:
        self._pattern = pattern
        self._recent: deque[StreamedEvent] = deque(maxlen=_RING_SIZE)
        self._queues: set[asyncio.Queue[StreamedEvent]] = set()
        self._sequence = 0
        self._detach = None

    def attach(self, bus: EventBus) -> None:
        if self._detach is not None:
            return
        self._detach = bus.subscribe(self._pattern, self._on_event)

    def detach(self) -> None:
        if self._detach is not None:
            self._detach()
            self._detach = None

    async def _on_event(self, event: Event) -> None:
        self._sequence += 1
        streamed = StreamedEvent(
            sequence=self._sequence,
            name=event.name,
            category=getattr(event.category, "value", str(event.category)),
            payload=dict(event.payload),
            correlation_id=event.correlation_id,
        )
        self._recent.append(streamed)
        for queue in list(self._queues):
            try:
                queue.put_nowait(streamed)
            except asyncio.QueueFull:
                # Drop the consumer's oldest event, never block the bus.
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
                queue.put_nowait(streamed)

    def recent(self, *, after_sequence: int = 0,
               limit: int = 100) -> list[StreamedEvent]:
        return [e for e in self._recent if e.sequence > after_sequence][:limit]

    def subscribe(self) -> asyncio.Queue[StreamedEvent]:
        queue: asyncio.Queue[StreamedEvent] = asyncio.Queue(maxsize=_QUEUE_SIZE)
        self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[StreamedEvent]) -> None:
        self._queues.discard(queue)
