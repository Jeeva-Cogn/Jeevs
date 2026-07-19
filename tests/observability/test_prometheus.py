"""Prometheus exposition renders the real metrics registry, honestly."""

from __future__ import annotations

from jeevs.metrics import MetricsRegistry
from jeevs.observability import render_metrics, render_prometheus


def test_counters_gauges_and_histograms_render() -> None:
    registry = MetricsRegistry()
    registry.count("autonomy.tasks.total", 3, {"status": "succeeded"})
    registry.gauge("workers.active", 5)
    registry.observe("autonomy.task_latency.seconds", 0.10)
    registry.observe("autonomy.task_latency.seconds", 0.20)

    text = render_metrics(registry)
    # Dots become underscores; labels are preserved.
    assert 'autonomy_tasks_total{status="succeeded"} 3' in text
    assert "workers_active 5" in text
    assert "# TYPE autonomy_tasks_total counter" in text
    assert "autonomy_task_latency_seconds_count" in text
    assert 'stat="min"' in text and 'stat="max"' in text


def test_empty_registry_renders_without_error() -> None:
    assert render_prometheus(MetricsRegistry().snapshot()) == "\n"


def test_metric_names_are_prometheus_safe() -> None:
    registry = MetricsRegistry()
    registry.count("a.b-c/d", 1)
    text = render_metrics(registry)
    # No dots, dashes, or slashes survive in the series name.
    series = [ln for ln in text.splitlines() if not ln.startswith("#")]
    assert series
    name = series[0].split()[0].split("{")[0]
    assert all(ch.isalnum() or ch in "_:" for ch in name)
