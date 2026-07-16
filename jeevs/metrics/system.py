"""Metrics system — quantitative self-observation.

The metrics system answers "is the OS getting better or worse?" with numbers
instead of impressions. Three instrument types cover every need: counters
(monotonic totals), gauges (point-in-time values), and histograms
(distributions of durations and sizes). Subsystems emit through the shared
:class:`MetricsRegistry`; most core metrics are derived automatically by a
bus subscriber that maps events to instruments, so instrumenting a subsystem
usually means emitting the right events, not calling metrics APIs.

Canonical names live in :class:`CoreMetrics` so dashboards and alerts never
chase renamed strings. Naming convention: ``<subsystem>.<noun>.<unit>``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum


class InstrumentKind(StrEnum):
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"


class CoreMetrics:
    """Canonical metric names emitted by the core subsystems."""

    # Workflow throughput and reliability
    WORKFLOW_RUNS_TOTAL = "workflow.runs.total"
    WORKFLOW_FAILURES_TOTAL = "workflow.failures.total"
    STEP_DURATION_SECONDS = "workflow.step_duration.seconds"
    STEP_RETRIES_TOTAL = "workflow.step_retries.total"

    # Token economics
    TOKENS_SPENT_TOTAL = "tokens.spent.total"           # labeled by model
    BUDGET_UTILIZATION = "tokens.budget_utilization.ratio"
    COMPACTIONS_TOTAL = "tokens.compactions.total"

    # Quality signals
    GATE_FAILURES_TOTAL = "quality.gate_failures.total"  # labeled by gate
    VERIFICATION_FAILURES_TOTAL = "verification.failures.total"

    # Governance posture
    ESCALATIONS_TOTAL = "governance.escalations.total"
    DENIALS_TOTAL = "governance.denials.total"

    # Extension health
    PLUGIN_FAILURES_TOTAL = "extension.plugin_failures.total"
    SKILL_SUCCESS_RATE = "extension.skill_success.ratio"  # labeled by skill

    # Routing efficiency
    MODEL_FALLBACKS_TOTAL = "routing.fallbacks.total"


Labels = tuple[tuple[str, str], ...]


def _labels(labels: dict[str, str] | None) -> Labels:
    return tuple(sorted((labels or {}).items()))


@dataclass(slots=True)
class HistogramSummary:
    count: int = 0
    total: float = 0.0
    minimum: float = math.inf
    maximum: float = -math.inf

    def observe(self, value: float) -> None:
        self.count += 1
        self.total += value
        self.minimum = min(self.minimum, value)
        self.maximum = max(self.maximum, value)

    @property
    def mean(self) -> float:
        return self.total / self.count if self.count else 0.0


class MetricsRegistry:
    """In-memory instrument store; the flush loop serializes snapshots to

    ``.jeevs/metrics``. Exporters (Prometheus, OTLP) attach as plugins that
    read the same snapshot — the registry has no exporter dependencies."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._counters: dict[tuple[str, Labels], float] = {}
        self._gauges: dict[tuple[str, Labels], float] = {}
        self._histograms: dict[tuple[str, Labels], HistogramSummary] = {}

    def count(self, name: str, value: float = 1.0, labels: dict[str, str] | None = None) -> None:
        if not self.enabled:
            return
        key = (name, _labels(labels))
        self._counters[key] = self._counters.get(key, 0.0) + value

    def gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        if not self.enabled:
            return
        self._gauges[(name, _labels(labels))] = value

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        if not self.enabled:
            return
        key = (name, _labels(labels))
        self._histograms.setdefault(key, HistogramSummary()).observe(value)

    def snapshot(self) -> dict[str, dict[str, float | dict[str, float]]]:
        """JSON-serializable view of every instrument, for flush and export."""

        def render_key(key: tuple[str, Labels]) -> str:
            name, labels = key
            if not labels:
                return name
            rendered = ",".join(f"{k}={v}" for k, v in labels)
            return f"{name}{{{rendered}}}"

        return {
            "counters": {render_key(k): v for k, v in self._counters.items()},
            "gauges": {render_key(k): v for k, v in self._gauges.items()},
            "histograms": {
                render_key(k): {
                    "count": h.count,
                    "mean": h.mean,
                    "min": h.minimum if h.count else 0.0,
                    "max": h.maximum if h.count else 0.0,
                }
                for k, h in self._histograms.items()
            },
        }
