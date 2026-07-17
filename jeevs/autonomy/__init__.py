"""The autonomy layer — Jeevs as an autonomous engineering operating system.

Phase 5 composes the frozen Phase 1–4 contracts into autonomous behaviour;
it does not reimplement them. Everything here reuses the operating system's
existing abstractions:

- the event bus and persistence layer (durable event log, :mod:`.events`);
- the metrics registry (telemetry, tracing, timeline, :mod:`.telemetry`);
- the memory and run stores (tiered memory manager, :mod:`.memory`);
- routing profiles and pricing (goal planner, :mod:`.planner`);
- the workflow engine and Prime's orchestration discipline (autonomous
  executor with cancel/rollback/priority, :mod:`.orchestrator`);
- the plugin runtime (marketplace foundation, :mod:`.marketplace`);
- engineering intelligence and plugin health (learning layer,
  :mod:`.learning`).

No frozen package is modified; the autonomy layer plugs into public seams.
"""

from jeevs.autonomy.events import (
    AutonomyEvents,
    EventLog,
    StoredEvent,
    all_autonomy_events,
    autonomy_event,
    category_of,
)
from jeevs.autonomy.memory import (
    MemoryManager,
    MemorySummary,
    MemoryUnavailable,
)
from jeevs.autonomy.telemetry import (
    AutonomyMetrics,
    Span,
    TelemetryCollector,
    TimelineEntry,
    Tracer,
    log_context,
    structured_logger,
)

__all__ = [
    "AutonomyEvents",
    "AutonomyMetrics",
    "EventLog",
    "MemoryManager",
    "MemorySummary",
    "MemoryUnavailable",
    "Span",
    "StoredEvent",
    "TelemetryCollector",
    "TimelineEntry",
    "Tracer",
    "all_autonomy_events",
    "autonomy_event",
    "category_of",
    "log_context",
    "structured_logger",
]
