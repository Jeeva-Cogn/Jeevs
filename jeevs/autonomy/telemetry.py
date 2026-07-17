"""Observability — telemetry, tracing, timeline, and structured logging.

The OS already has a metrics registry (:class:`jeevs.metrics.MetricsRegistry`)
with counters, gauges, and histograms. This module is the autonomy layer's
*production telemetry* over it: the canonical instrument names for
autonomous execution, a lightweight trace/span model, an execution
timeline, and structured (JSON) logging — none of which duplicates the
registry; they feed it and read it back.

Nothing here blocks work: recording a metric, opening a span, or emitting a
log line is cheap and side-effect-free beyond in-memory/registry writes.
Cache-hit rate, latency, cost, retries, failures, and durations are all
recorded through the one registry so a single snapshot answers them.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.metrics import MetricsRegistry


class AutonomyMetrics:
    """Canonical telemetry instrument names for the autonomy layer."""

    TASK_LATENCY_SECONDS = "autonomy.task_latency.seconds"       # histogram
    TASK_DURATION_SECONDS = "autonomy.task_duration.seconds"     # histogram
    RUN_DURATION_SECONDS = "autonomy.run_duration.seconds"       # histogram
    TASKS_TOTAL = "autonomy.tasks.total"                         # counter (status)
    RETRIES_TOTAL = "autonomy.retries.total"                     # counter
    FAILURES_TOTAL = "autonomy.failures.total"                   # counter
    ROLLBACKS_TOTAL = "autonomy.rollbacks.total"                 # counter
    TOKENS_TOTAL = "autonomy.tokens.total"                       # counter (model)
    COST_UNITS_TOTAL = "autonomy.cost_units.total"               # counter
    PROVIDER_FAILURES_TOTAL = "autonomy.provider_failures.total"  # counter
    CACHE_HITS_TOTAL = "autonomy.cache.hits"                     # counter
    CACHE_MISSES_TOTAL = "autonomy.cache.misses"                 # counter


# -- structured logging ---------------------------------------------------------

class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in getattr(record, "context", {}).items():
            payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def structured_logger(name: str = "jeevs.autonomy",
                      level: int = logging.INFO) -> logging.Logger:
    """A JSON-emitting logger. Idempotent: one handler per logger."""
    logger = logging.getLogger(name)
    if not any(isinstance(h, logging.StreamHandler)
               and isinstance(h.formatter, _JsonFormatter)
               for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(_JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


def log_context(logger: logging.Logger, level: int, message: str,
                **context: Any) -> None:
    """Emit a structured line carrying ``context`` as JSON fields."""
    logger.log(level, message, extra={"context": context})


# -- tracing --------------------------------------------------------------------

@dataclass(slots=True)
class Span:
    """One timed operation within a trace."""

    span_id: str
    trace_id: str
    name: str
    parent_id: str | None
    started_at: float
    ended_at: float | None = None
    status: str = "open"
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> float:
        end = self.ended_at if self.ended_at is not None else time.monotonic()
        return (end - self.started_at) * 1000


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """One event on the execution timeline, JSON-safe."""

    at: str
    kind: str                  # "span" | "event"
    name: str
    trace_id: str | None
    correlation_id: str | None
    detail: dict[str, Any] = field(default_factory=dict)


class Tracer:
    """Trace/span tracker with an execution timeline and metric emission.

    A trace groups spans under one ``trace_id`` (typically a run); each span
    times an operation and records to the metrics registry on close. The
    timeline is the ordered, human-readable record of what happened when —
    the "execution timeline" an operator reads to see a workflow unfold.
    """

    def __init__(self, metrics: MetricsRegistry | None = None) -> None:
        self._metrics = metrics or MetricsRegistry()
        self._spans: dict[str, Span] = {}
        self._timeline: list[TimelineEntry] = []

    def start_span(self, name: str, *, trace_id: str, parent_id: str | None = None,
                   attributes: dict[str, Any] | None = None) -> Span:
        span = Span(
            span_id=uuid.uuid4().hex[:16],
            trace_id=trace_id,
            name=name,
            parent_id=parent_id,
            started_at=time.monotonic(),
            attributes=dict(attributes or {}),
        )
        self._spans[span.span_id] = span
        return span

    def end_span(self, span: Span, *, status: str = "ok",
                 metric: str | None = None,
                 labels: dict[str, str] | None = None) -> None:
        span.ended_at = time.monotonic()
        span.status = status
        if metric is not None:
            self._metrics.observe(metric, span.duration_ms / 1000, labels)
        self._timeline.append(TimelineEntry(
            at=datetime.now(UTC).isoformat(), kind="span", name=span.name,
            trace_id=span.trace_id, correlation_id=span.trace_id,
            detail={"span_id": span.span_id, "status": status,
                    "duration_ms": round(span.duration_ms, 3),
                    **span.attributes},
        ))

    @contextmanager
    def span(self, name: str, *, trace_id: str, parent_id: str | None = None,
             metric: str | None = None, labels: dict[str, str] | None = None,
             attributes: dict[str, Any] | None = None) -> Iterator[Span]:
        span = self.start_span(name, trace_id=trace_id, parent_id=parent_id,
                               attributes=attributes)
        try:
            yield span
        except Exception:
            self.end_span(span, status="error", metric=metric, labels=labels)
            raise
        else:
            self.end_span(span, status="ok", metric=metric, labels=labels)

    def mark(self, name: str, *, trace_id: str | None = None,
             correlation_id: str | None = None, **detail: Any) -> None:
        """Record a point event on the timeline (no duration)."""
        self._timeline.append(TimelineEntry(
            at=datetime.now(UTC).isoformat(), kind="event", name=name,
            trace_id=trace_id, correlation_id=correlation_id, detail=detail,
        ))

    def timeline(self, *, trace_id: str | None = None) -> list[dict[str, Any]]:
        entries = self._timeline
        if trace_id is not None:
            entries = [e for e in entries if e.trace_id == trace_id]
        return [asdict(e) for e in entries]

    def spans(self, *, trace_id: str | None = None) -> list[Span]:
        spans = list(self._spans.values())
        if trace_id is not None:
            spans = [s for s in spans if s.trace_id == trace_id]
        return sorted(spans, key=lambda s: s.started_at)


class TelemetryCollector:
    """One façade for the autonomy layer's production telemetry.

    Wraps a metrics registry with typed recorders for the operational
    questions (latency, tokens, cost, retries, failures, cache hit rate,
    durations) plus a tracer for spans/timeline. `snapshot` returns the
    whole picture from the one registry.
    """

    def __init__(self, metrics: MetricsRegistry | None = None) -> None:
        self.metrics = metrics or MetricsRegistry()
        self.tracer = Tracer(self.metrics)

    # -- recorders --------------------------------------------------------------

    def record_task(self, *, status: str, duration_seconds: float,
                    specialist: str = "") -> None:
        labels = {"status": status}
        if specialist:
            labels["specialist"] = specialist
        self.metrics.count(AutonomyMetrics.TASKS_TOTAL, 1.0, labels)
        self.metrics.observe(AutonomyMetrics.TASK_DURATION_SECONDS,
                             duration_seconds, {"status": status})
        if status == "failed":
            self.metrics.count(AutonomyMetrics.FAILURES_TOTAL)

    def record_latency(self, seconds: float, *, operation: str = "") -> None:
        self.metrics.observe(AutonomyMetrics.TASK_LATENCY_SECONDS, seconds,
                             {"operation": operation} if operation else None)

    def record_run(self, duration_seconds: float, *, outcome: str) -> None:
        self.metrics.observe(AutonomyMetrics.RUN_DURATION_SECONDS,
                             duration_seconds, {"outcome": outcome})

    def record_retry(self, *, task: str = "") -> None:
        self.metrics.count(AutonomyMetrics.RETRIES_TOTAL, 1.0,
                           {"task": task} if task else None)

    def record_rollback(self, *, task: str = "") -> None:
        self.metrics.count(AutonomyMetrics.ROLLBACKS_TOTAL, 1.0,
                           {"task": task} if task else None)

    def record_tokens(self, tokens: int, *, model: str) -> None:
        self.metrics.count(AutonomyMetrics.TOKENS_TOTAL, float(tokens),
                           {"model": model})

    def record_cost(self, cost_units: float, *, model: str = "") -> None:
        self.metrics.count(AutonomyMetrics.COST_UNITS_TOTAL, cost_units,
                           {"model": model} if model else None)

    def record_provider_failure(self, *, provider: str) -> None:
        self.metrics.count(AutonomyMetrics.PROVIDER_FAILURES_TOTAL, 1.0,
                           {"provider": provider})

    def record_cache(self, *, hit: bool) -> None:
        name = (AutonomyMetrics.CACHE_HITS_TOTAL if hit
                else AutonomyMetrics.CACHE_MISSES_TOTAL)
        self.metrics.count(name)

    def cache_hit_rate(self) -> float:
        snap = self.metrics.snapshot()
        hits = _counter_total(snap, AutonomyMetrics.CACHE_HITS_TOTAL)
        misses = _counter_total(snap, AutonomyMetrics.CACHE_MISSES_TOTAL)
        total = hits + misses
        return hits / total if total else 0.0

    def snapshot(self) -> dict[str, Any]:
        return {
            "metrics": self.metrics.snapshot(),
            "cache_hit_rate": round(self.cache_hit_rate(), 4),
            "timeline_entries": len(self.tracer.timeline()),
        }

    def timeline(self, *, trace_id: str | None = None) -> list[dict[str, Any]]:
        return self.tracer.timeline(trace_id=trace_id)


def _counter_total(snapshot: dict[str, Any], name: str) -> float:
    """Sum a counter across all label combinations from a registry snapshot.

    The registry renders keys as ``name`` (no labels) or ``name{k=v,...}``,
    nested under the ``counters`` section."""
    total = 0.0
    for key, value in snapshot.get("counters", {}).items():
        if (key == name or key.startswith(f"{name}{{")) and \
                isinstance(value, (int, float)):
            total += value
    return total
