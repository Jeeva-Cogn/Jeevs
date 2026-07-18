"""Production observability — one pane of glass over the existing telemetry.

Phase 5E already records latency, tokens, cost, retries, failures, cache hit
rate, spans, and a timeline. This layer *composes* that telemetry (plus live
subsystem stats — queue depth, scheduler jobs, provider health) into a single
:class:`ObservabilitySnapshot`, derives cost analytics from the recorded
per-model counters, and renders human-readable dashboards and execution
timelines. It reads existing data; it does not instrument anything anew.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.autonomy.telemetry import AutonomyMetrics, TelemetryCollector

_LABEL_RE = re.compile(r"^(?P<name>[^{]+)\{(?P<labels>.*)\}$")


def _parse_labels(key: str) -> tuple[str, dict[str, str]]:
    match = _LABEL_RE.match(key)
    if not match:
        return key, {}
    labels = {}
    for pair in match.group("labels").split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            labels[k] = v
    return match.group("name"), labels


def cost_analytics(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Per-model token and cost breakdown from the recorded counters.

    Accepts either a full :meth:`TelemetryCollector.snapshot` (with a nested
    ``metrics`` key) or a bare metrics-registry snapshot."""
    metrics = snapshot.get("metrics", snapshot)
    counters = metrics.get("counters", {})
    by_model: dict[str, dict[str, float]] = {}
    for key, value in counters.items():
        name, labels = _parse_labels(key)
        model = labels.get("model", "unattributed")
        bucket = by_model.setdefault(model, {"tokens": 0.0, "cost_units": 0.0})
        if name == AutonomyMetrics.TOKENS_TOTAL:
            bucket["tokens"] += value
        elif name == AutonomyMetrics.COST_UNITS_TOTAL:
            bucket["cost_units"] += value
    total_tokens = sum(b["tokens"] for b in by_model.values())
    total_cost = sum(b["cost_units"] for b in by_model.values())
    return {
        "total_tokens": total_tokens,
        "total_cost_units": total_cost,
        "by_model": by_model,
    }


@dataclass(frozen=True, slots=True)
class ObservabilitySnapshot:
    telemetry: dict[str, Any]
    cost: dict[str, Any]
    queue: dict[str, int] = field(default_factory=dict)
    scheduler: dict[str, Any] = field(default_factory=dict)
    providers: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "telemetry": self.telemetry,
            "cost": self.cost,
            "queue": self.queue,
            "scheduler": self.scheduler,
            "providers": self.providers,
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)


async def build_snapshot(
    telemetry: TelemetryCollector, *,
    coordinator: Any | None = None,
    scheduler: Any | None = None,
    provider_service: Any | None = None,
) -> ObservabilitySnapshot:
    """Gather a point-in-time snapshot from the telemetry and any live
    subsystems passed in. Every argument is optional — the dashboard renders
    whatever is available."""
    tel = telemetry.snapshot()
    queue_stats: dict[str, int] = {}
    scheduler_stats: dict[str, Any] = {}
    providers: dict[str, Any] = {}

    if coordinator is not None:
        queue_stats = await coordinator.queue_stats()
    if scheduler is not None:
        jobs = await scheduler.jobs()
        scheduler_stats = {
            "jobs": len(jobs),
            "enabled": sum(1 for j in jobs if getattr(j, "enabled", True)),
        }
    if provider_service is not None:
        providers = {"registered": list(provider_service.providers())}

    return ObservabilitySnapshot(
        telemetry=tel,
        cost=cost_analytics(tel),
        queue=queue_stats,
        scheduler=scheduler_stats,
        providers=providers,
        generated_at=datetime.now(UTC).isoformat(),
    )


def _bar(value: float, total: float, width: int = 24) -> str:
    if total <= 0:
        return " " * width
    filled = round((value / total) * width)
    return "█" * filled + "·" * (width - filled)


def render_dashboard(snapshot: ObservabilitySnapshot) -> str:
    """A compact text dashboard an on-call engineer can read at a glance."""
    tel = snapshot.telemetry
    metrics = tel.get("metrics", tel)
    counters = metrics.get("counters", {})
    histograms = metrics.get("histograms", {})
    lines = ["JEEVS OBSERVABILITY DASHBOARD", "=" * 60,
             f"generated: {snapshot.generated_at}", ""]

    # Task throughput and reliability.
    tasks = sum(v for k, v in counters.items()
                if k.startswith(AutonomyMetrics.TASKS_TOTAL))
    failures = sum(v for k, v in counters.items()
                   if k.startswith(AutonomyMetrics.FAILURES_TOTAL))
    retries = sum(v for k, v in counters.items()
                  if k.startswith(AutonomyMetrics.RETRIES_TOTAL))
    lines += [
        "TASKS",
        f"  total     {int(tasks)}",
        f"  failures  {int(failures)}",
        f"  retries   {int(retries)}",
        f"  cache hit {tel.get('cache_hit_rate', 0.0):.1%}",
        "",
    ]

    # Latency (from the task-latency histogram, if present).
    lat = next((v for k, v in histograms.items()
                if k.startswith(AutonomyMetrics.TASK_LATENCY_SECONDS)), None)
    if lat:
        lines += ["LATENCY (task, seconds)",
                  f"  mean {lat['mean']:.4f}  min {lat['min']:.4f}  "
                  f"max {lat['max']:.4f}  n={int(lat['count'])}", ""]

    # Cost analytics.
    cost = snapshot.cost
    lines += ["COST",
              f"  tokens {int(cost['total_tokens'])}  "
              f"cost_units {cost['total_cost_units']:.4f}"]
    for model, bucket in sorted(cost["by_model"].items()):
        lines.append(f"    {model:20s} {_bar(bucket['tokens'], cost['total_tokens'])} "
                     f"{int(bucket['tokens'])} tok")
    lines.append("")

    # Live subsystem stats.
    if snapshot.queue:
        rendered = "  ".join(f"{k}={v}" for k, v in sorted(snapshot.queue.items()))
        lines += ["QUEUE", f"  {rendered}", ""]
    if snapshot.scheduler:
        lines += ["SCHEDULER",
                  f"  jobs={snapshot.scheduler.get('jobs', 0)} "
                  f"enabled={snapshot.scheduler.get('enabled', 0)}", ""]
    if snapshot.providers:
        lines += ["PROVIDERS",
                  f"  {', '.join(snapshot.providers.get('registered', []))}", ""]

    return "\n".join(lines).rstrip() + "\n"


def render_timeline(entries: list[dict[str, Any]]) -> str:
    """Render the execution timeline (the tracer's ordered span/event log) as
    a readable text list — the shape :meth:`Tracer.timeline` emits."""
    if not entries:
        return "(empty timeline)\n"
    marker = {"span": "▸", "event": "•"}
    lines = ["EXECUTION TIMELINE", "-" * 48]
    for entry in entries:
        kind = entry.get("kind", "event")
        detail = entry.get("detail", {})
        extra = ""
        if "duration_ms" in detail:
            extra = f"  ({detail['duration_ms']:.1f}ms)"
        elif "status" in detail:
            extra = f"  [{detail['status']}]"
        lines.append(f"{marker.get(kind, '•')} {entry.get('name', '?')}{extra}")
    return "\n".join(lines) + "\n"


def render_spans(spans: list[Any], *, width: int = 40) -> str:
    """Render timed :class:`Span` objects as a text Gantt chart, using each
    span's real ``started_at`` and ``duration_ms``."""
    timed = [s for s in spans if getattr(s, "ended_at", None) is not None]
    if not timed:
        return "(no completed spans)\n"
    lo = min(s.started_at for s in timed)
    hi = max(s.ended_at for s in timed)
    span_s = max(hi - lo, 1e-9)
    lines = ["EXECUTION GANTT", "-" * (width + 30)]
    for span in sorted(timed, key=lambda s: s.started_at):
        start = int(((span.started_at - lo) / span_s) * width)
        end = max(start + 1, int(((span.ended_at - lo) / span_s) * width))
        bar = (" " * start + "█" * (end - start))[:width].ljust(width)
        lines.append(f"{span.name[:20]:20s} |{bar}| {span.duration_ms:.1f}ms")
    return "\n".join(lines) + "\n"
