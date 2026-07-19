"""Observability — one pane of glass over the Phase 5E telemetry.

Composes the existing telemetry (latency, tokens, cost, retries, failures,
cache hit rate, spans, timeline) with live subsystem stats into a unified
snapshot, derives cost analytics from the recorded counters, and renders text
dashboards, execution timelines, and span Gantt charts. It reads existing
data — it adds no new instrumentation.

The Command Center (:mod:`jeevs.observability.command_center`) is the
executive view: Prime, projects, background jobs, knowledge, tools, and
learning aggregated from live components, with disconnected panels
disclosed rather than defaulted.
"""

from jeevs.observability.command_center import (
    CommandCenter,
    CommandCenterSnapshot,
    render_command_center,
)
from jeevs.observability.dashboard import (
    ObservabilitySnapshot,
    build_snapshot,
    cost_analytics,
    render_dashboard,
    render_spans,
    render_timeline,
)

__all__ = [
    "CommandCenter",
    "CommandCenterSnapshot",
    "ObservabilitySnapshot",
    "build_snapshot",
    "cost_analytics",
    "render_command_center",
    "render_dashboard",
    "render_spans",
    "render_timeline",
]
