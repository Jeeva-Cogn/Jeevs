"""Observability — one pane of glass over the Phase 5E telemetry.

Composes the existing telemetry (latency, tokens, cost, retries, failures,
cache hit rate, spans, timeline) with live subsystem stats into a unified
snapshot, derives cost analytics from the recorded counters, and renders text
dashboards, execution timelines, and span Gantt charts. It reads existing
data — it adds no new instrumentation.
"""

from jeevs.observability.dashboard import (
    ObservabilitySnapshot,
    build_snapshot,
    cost_analytics,
    render_dashboard,
    render_spans,
    render_timeline,
)
from jeevs.observability.prometheus import render_metrics, render_prometheus

__all__ = [
    "ObservabilitySnapshot",
    "build_snapshot",
    "cost_analytics",
    "render_dashboard",
    "render_metrics",
    "render_prometheus",
    "render_spans",
    "render_timeline",
]
