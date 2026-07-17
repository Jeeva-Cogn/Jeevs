"""Observability: telemetry recorders, tracing/timeline, structured logs."""

import json
import logging
import time

from jeevs.autonomy import (
    AutonomyMetrics,
    TelemetryCollector,
    Tracer,
    log_context,
    structured_logger,
)
from jeevs.metrics import MetricsRegistry


def test_records_feed_the_one_registry() -> None:
    tel = TelemetryCollector()
    tel.record_task(status="succeeded", duration_seconds=1.5,
                    specialist="api-contract-architect")
    tel.record_task(status="failed", duration_seconds=0.5)
    tel.record_retry(task="implement")
    tel.record_tokens(1200, model="claude-opus-4-8")
    tel.record_cost(0.03, model="claude-opus-4-8")
    tel.record_provider_failure(provider="anthropic")

    snap = tel.snapshot()["metrics"]
    counters = snap["counters"]
    assert counters[AutonomyMetrics.TASKS_TOTAL
                    + "{specialist=api-contract-architect,status=succeeded}"] == 1.0
    assert counters[AutonomyMetrics.FAILURES_TOTAL] == 1.0
    assert counters[AutonomyMetrics.RETRIES_TOTAL + "{task=implement}"] == 1.0
    assert counters[AutonomyMetrics.TOKENS_TOTAL + "{model=claude-opus-4-8}"] == 1200
    histograms = snap["histograms"]
    assert histograms[AutonomyMetrics.TASK_DURATION_SECONDS
                      + "{status=succeeded}"]["count"] == 1


def test_cache_hit_rate() -> None:
    tel = TelemetryCollector()
    assert tel.cache_hit_rate() == 0.0
    for _ in range(3):
        tel.record_cache(hit=True)
    tel.record_cache(hit=False)
    assert tel.cache_hit_rate() == 0.75


def test_span_records_duration_metric_and_timeline() -> None:
    metrics = MetricsRegistry()
    tracer = Tracer(metrics)
    with tracer.span("plan", trace_id="run-1",
                     metric=AutonomyMetrics.TASK_DURATION_SECONDS,
                     labels={"status": "ok"}) as span:
        time.sleep(0.005)
        span.attributes["tasks"] = 3
    assert span.status == "ok"
    assert span.duration_ms > 0

    timeline = tracer.timeline(trace_id="run-1")
    assert len(timeline) == 1
    assert timeline[0]["kind"] == "span"
    assert timeline[0]["detail"]["tasks"] == 3
    hist = metrics.snapshot()["histograms"]
    assert hist[f"{AutonomyMetrics.TASK_DURATION_SECONDS}{{status=ok}}"]["count"] == 1


def test_span_records_error_status_on_exception() -> None:
    tracer = Tracer()
    try:
        with tracer.span("boom", trace_id="t"):
            raise ValueError("fail")
    except ValueError:
        pass
    spans = tracer.spans(trace_id="t")
    assert spans[0].status == "error"
    assert tracer.timeline()[0]["detail"]["status"] == "error"


def test_nested_spans_share_a_trace() -> None:
    tracer = Tracer()
    parent = tracer.start_span("run", trace_id="t1")
    child = tracer.start_span("task", trace_id="t1", parent_id=parent.span_id)
    tracer.end_span(child)
    tracer.end_span(parent)
    assert child.parent_id == parent.span_id
    assert len(tracer.spans(trace_id="t1")) == 2


def test_timeline_marks_point_events() -> None:
    tracer = Tracer()
    tracer.mark("provider.failure", trace_id="t", provider="anthropic")
    entry = tracer.timeline()[0]
    assert entry["kind"] == "event"
    assert entry["name"] == "provider.failure"
    assert entry["detail"]["provider"] == "anthropic"


def test_structured_logger_emits_json(capsys) -> None:
    logger = structured_logger("jeevs.autonomy.test", level=logging.INFO)
    log_context(logger, logging.INFO, "task completed",
                task="implement", duration_ms=42)
    line = capsys.readouterr().err.strip()
    record = json.loads(line)
    assert record["message"] == "task completed"
    assert record["task"] == "implement"
    assert record["duration_ms"] == 42
    assert record["level"] == "INFO"


def test_structured_logger_is_idempotent() -> None:
    a = structured_logger("jeevs.autonomy.idem")
    b = structured_logger("jeevs.autonomy.idem")
    assert a is b
    assert len(a.handlers) == 1
