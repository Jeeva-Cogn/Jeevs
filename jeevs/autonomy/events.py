"""Durable event log and the autonomy event catalog.

The OS already has an async event bus (:class:`jeevs.events.EventBus`) with
pattern subscriptions and async delivery, and Phase 4 added an in-memory
streaming bridge. This module adds the two things the autonomy layer needs
on top of that transport, **without touching the frozen event system**:

- :class:`AutonomyEvents` — a name catalog for the autonomous layer's
  events (task/plan/provider/session/audit). They are plain strings on the
  existing bus, reusing :class:`jeevs.events.EventCategory`; the frozen
  :class:`jeevs.events.CoreEvents` catalog is not modified. ``PluginLoaded``
  already exists as ``CoreEvents.PLUGIN_LOADED`` and is reused verbatim.
- :class:`EventLog` — a **durable** log over the persistence layer, with
  filtering and replay. The bus delivers live; the log remembers. It
  subscribes to the bus (observation only) and persists every event as a
  JSON document keyed by a monotonic sequence, so events survive restarts
  and can be replayed by name, category, correlation id, or time.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from fnmatch import fnmatch
from typing import Any

from jeevs.events import Event, EventBus, EventCategory
from jeevs.persistence import KeyValueStore

_LOG_NS = "event-log"
_META_NS = "event-log-meta"
_SEQ_KEY = "sequence"


class AutonomyEvents:
    """Event names for the autonomy layer. Strings on the frozen bus.

    Grouped under the ``autonomy.`` namespace so they never collide with the
    kernel/subsystem catalog and stay greppable."""

    # Execution lifecycle (EventCategory.WORKFLOW).
    TASK_STARTED = "autonomy.task.started"
    TASK_COMPLETED = "autonomy.task.completed"
    TASK_FAILED = "autonomy.task.failed"
    TASK_CANCELLED = "autonomy.task.cancelled"
    TASK_ROLLED_BACK = "autonomy.task.rolled_back"
    RUN_STARTED = "autonomy.run.started"
    RUN_COMPLETED = "autonomy.run.completed"
    RUN_PAUSED = "autonomy.run.paused"
    RUN_RESUMED = "autonomy.run.resumed"
    RUN_CANCELLED = "autonomy.run.cancelled"

    # Planning (EventCategory.WORKFLOW).
    PLAN_CREATED = "autonomy.plan.created"
    PLAN_REVISED = "autonomy.plan.revised"

    # Providers (EventCategory.RESOURCE) — PluginLoaded reuses CoreEvents.
    PROVIDER_FAILURE = "autonomy.provider.failure"

    # Sessions & audit.
    SESSION_RECOVERED = "autonomy.session.recovered"
    AUDIT_EVENT = "autonomy.audit.event"


@dataclass(frozen=True, slots=True)
class StoredEvent:
    """One event as it is durably recorded and replayed."""

    sequence: int
    event_id: str
    name: str
    category: str
    payload: dict[str, Any]
    source: str
    correlation_id: str | None
    occurred_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "event_id": self.event_id,
            "name": self.name,
            "category": self.category,
            "payload": self.payload,
            "source": self.source,
            "correlation_id": self.correlation_id,
            "occurred_at": self.occurred_at,
        }

    @classmethod
    def from_document(cls, doc: dict[str, Any]) -> StoredEvent:
        return cls(
            sequence=doc["sequence"],
            event_id=doc["event_id"],
            name=doc["name"],
            category=doc["category"],
            payload=doc["payload"],
            source=doc["source"],
            correlation_id=doc["correlation_id"],
            occurred_at=doc["occurred_at"],
        )


class EventLog:
    """Durable, replayable event history over the persistence KV layer.

    Every appended event gets a monotonic sequence (persisted, so it
    survives restarts) and is stored as a JSON document. Replay reads back
    in sequence order with optional filtering. A collector failure never
    fails the producer: :meth:`_on_event` swallows storage errors the same
    way the bus swallows subscriber errors — a lost log entry is a lost
    dashboard row, never lost work.
    """

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv
        self._sequence = 0
        self._loaded = False
        self._detach: Callable[[], None] | None = None

    async def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        meta = await self._kv.get(_META_NS, _SEQ_KEY)
        self._sequence = int(meta["value"]) if meta else 0
        self._loaded = True

    # -- capture ----------------------------------------------------------------

    def attach(self, bus: EventBus, *, pattern: str = "*") -> None:
        """Persist every matching bus event. Idempotent."""
        if self._detach is not None:
            return
        self._detach = bus.subscribe(pattern, self._on_event)

    def detach(self) -> None:
        if self._detach is not None:
            self._detach()
            self._detach = None

    async def _on_event(self, event: Event) -> None:
        # A log failure must not fail the producer, exactly as the bus
        # swallows subscriber errors.
        with contextlib.suppress(Exception):
            await self.append(event)

    async def append(self, event: Event) -> StoredEvent:
        await self._ensure_loaded()
        self._sequence += 1
        stored = StoredEvent(
            sequence=self._sequence,
            event_id=event.event_id,
            name=event.name,
            category=(event.category.value
                      if isinstance(event.category, EventCategory)
                      else str(event.category)),
            payload=dict(event.payload),
            source=event.source,
            correlation_id=event.correlation_id,
            occurred_at=event.occurred_at.isoformat(),
        )
        await self._kv.put(_LOG_NS, f"{self._sequence:012d}", stored.as_dict())
        await self._kv.put(_META_NS, _SEQ_KEY, {"value": self._sequence})
        return stored

    # -- replay -----------------------------------------------------------------

    async def replay(self, *, after_sequence: int = 0,
                     name_pattern: str | None = None,
                     category: str | None = None,
                     correlation_id: str | None = None,
                     since: datetime | None = None,
                     limit: int = 1000) -> list[StoredEvent]:
        """Events in sequence order, oldest first, matching every filter."""
        await self._ensure_loaded()
        out: list[StoredEvent] = []
        for key in await self._kv.keys(_LOG_NS):
            if int(key) <= after_sequence:
                continue
            doc = await self._kv.get(_LOG_NS, key)
            if doc is None:
                continue
            stored = StoredEvent.from_document(doc)
            if name_pattern is not None and not fnmatch(stored.name, name_pattern):
                continue
            if category is not None and stored.category != category:
                continue
            if correlation_id is not None and stored.correlation_id != correlation_id:
                continue
            if since is not None and _parse(stored.occurred_at) < since:
                continue
            out.append(stored)
            if len(out) >= limit:
                break
        return out

    async def count(self) -> int:
        await self._ensure_loaded()
        return self._sequence

    async def correlation(self, correlation_id: str) -> list[StoredEvent]:
        """Every event tied to one request — the causal trace."""
        return await self.replay(correlation_id=correlation_id)


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def autonomy_event(name: str, *, category: EventCategory = EventCategory.WORKFLOW,
                   payload: dict[str, Any] | None = None,
                   source: str = "autonomy",
                   correlation_id: str | None = None) -> Event:
    """Construct an autonomy-layer :class:`Event` on the frozen type."""
    return Event(name=name, category=category, payload=payload or {},
                 source=source, correlation_id=correlation_id)


def category_of(name: str) -> EventCategory:
    """The category an autonomy event name belongs to (for emitters)."""
    if name == AutonomyEvents.PROVIDER_FAILURE:
        return EventCategory.RESOURCE
    if name in (AutonomyEvents.SESSION_RECOVERED, AutonomyEvents.AUDIT_EVENT):
        return EventCategory.GOVERNANCE
    return EventCategory.WORKFLOW


def all_autonomy_events() -> Iterable[str]:
    return tuple(
        v for k, v in vars(AutonomyEvents).items()
        if not k.startswith("_") and isinstance(v, str)
    )
