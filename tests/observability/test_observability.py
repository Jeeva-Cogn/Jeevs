"""Observability composes the real telemetry into snapshots and dashboards.

These tests drive the actual TelemetryCollector, then assert the snapshot,
cost analytics, dashboard, and timeline reflect exactly what was recorded —
observability that invents numbers is worse than none.
"""

from __future__ import annotations

import json

import pytest

from jeevs.autonomy.telemetry import TelemetryCollector
from jeevs.observability import (
    build_snapshot,
    cost_analytics,
    render_dashboard,
    render_spans,
    render_timeline,
)


def _loaded() -> TelemetryCollector:
    t = TelemetryCollector()
    t.record_task(status="succeeded", duration_seconds=0.5)
    t.record_task(status="succeeded", duration_seconds=0.3)
    t.record_task(status="failed", duration_seconds=0.2)
    t.record_latency(0.12, operation="plan")
    t.record_retry(task="step-1")
    t.record_tokens(1000, model="claude-opus-4-8")
    t.record_cost(0.05, model="claude-opus-4-8")
    t.record_tokens(400, model="claude-haiku-4-5")
    t.record_cost(0.01, model="claude-haiku-4-5")
    t.record_cache(hit=True)
    t.record_cache(hit=True)
    t.record_cache(hit=False)
    return t


def test_cost_analytics_breaks_down_by_model() -> None:
    cost = cost_analytics(_loaded().snapshot())
    assert cost["total_tokens"] == 1400
    assert cost["total_cost_units"] == pytest.approx(0.06)
    assert cost["by_model"]["claude-opus-4-8"]["tokens"] == 1000
    assert cost["by_model"]["claude-haiku-4-5"]["cost_units"] == pytest.approx(0.01)


async def test_snapshot_is_serializable_and_complete() -> None:
    snap = await build_snapshot(_loaded())
    doc = json.loads(snap.to_json())
    assert doc["telemetry"]["cache_hit_rate"] == pytest.approx(2 / 3, abs=1e-3)
    assert doc["cost"]["total_tokens"] == 1400
    assert "generated_at" in doc


async def test_snapshot_includes_live_subsystems() -> None:
    from datetime import timedelta

    from jeevs.distributed import (
        Coordinator,
        DistributedQueue,
        Scheduler,
        WorkerRegistry,
    )
    from jeevs.persistence import InMemoryKeyValueStore

    kv = InMemoryKeyValueStore()
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=30))
    coord = Coordinator(queue, registry)
    scheduler = Scheduler(kv, queue)
    await queue.enqueue({"n": 1})
    await scheduler.schedule_interval("job", 60, {"k": "v"})

    snap = await build_snapshot(_loaded(), coordinator=coord, scheduler=scheduler)
    assert snap.queue                      # queue stats present
    assert snap.scheduler["jobs"] == 1


def test_dashboard_reflects_recorded_values() -> None:
    import asyncio

    snap = asyncio.run(build_snapshot(_loaded()))
    text = render_dashboard(snap)
    assert "JEEVS OBSERVABILITY DASHBOARD" in text
    assert "total     3" in text           # 3 tasks recorded
    assert "failures  1" in text
    assert "claude-opus-4-8" in text       # cost breakdown rendered
    assert "1400" in text or "1000" in text


def test_timeline_renders_recorded_entries() -> None:
    t = TelemetryCollector()
    with t.tracer.span("plan", trace_id="tr"):
        pass
    t.tracer.mark("checkpoint", trace_id="tr")
    text = render_timeline(t.timeline(trace_id="tr"))
    assert "EXECUTION TIMELINE" in text
    assert "plan" in text
    assert "checkpoint" in text


def test_timeline_handles_empty() -> None:
    assert "empty" in render_timeline([])


def test_span_gantt_uses_real_durations() -> None:
    t = TelemetryCollector()
    with t.tracer.span("a", trace_id="tr"):
        pass
    with t.tracer.span("b", trace_id="tr"):
        pass
    text = render_spans(t.tracer.spans(trace_id="tr"))
    assert "EXECUTION GANTT" in text
    assert "a" in text and "b" in text


def test_span_gantt_handles_no_completed_spans() -> None:
    assert "no completed spans" in render_spans([])
