"""Prometheus exposition — render the frozen metrics registry as text.

Composes :meth:`MetricsRegistry.snapshot` into the Prometheus text exposition
format so a `/metrics` scrape returns real counters, gauges, and histogram
summaries. It reads the existing metrics; it adds no new instrumentation and
invents no series. Point Prometheus at the endpoint and Grafana at Prometheus —
no code change, honest numbers.
"""

from __future__ import annotations

import re
from typing import Any

_UNSAFE = re.compile(r"[^a-zA-Z0-9_]")


def _sanitize(name: str) -> str:
    """Prometheus metric names allow [a-zA-Z0-9_:]; map dots to underscores."""
    return _UNSAFE.sub("_", name.replace(".", "_"))


def _split_labels(key: str) -> tuple[str, str]:
    """Split ``name{a=b,c=d}`` into a sanitized name and a Prometheus label set."""
    if "{" not in key:
        return _sanitize(key), ""
    name, _, rest = key.partition("{")
    labels = rest.rstrip("}")
    parts = []
    for pair in labels.split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            parts.append(f'{_sanitize(k)}="{v}"')
    return _sanitize(name), ("{" + ",".join(parts) + "}" if parts else "")


def render_prometheus(snapshot: dict[str, Any]) -> str:
    """Render a metrics-registry snapshot in Prometheus exposition format."""
    lines: list[str] = []

    for key, value in sorted(snapshot.get("counters", {}).items()):
        name, labels = _split_labels(key)
        lines.append(f"# TYPE {name} counter")
        lines.append(f"{name}{labels} {value}")

    for key, value in sorted(snapshot.get("gauges", {}).items()):
        name, labels = _split_labels(key)
        lines.append(f"# TYPE {name} gauge")
        lines.append(f"{name}{labels} {value}")

    for key, hist in sorted(snapshot.get("histograms", {}).items()):
        name, labels = _split_labels(key)
        inner = labels[1:-1] if labels else ""
        sep = "," if inner else ""
        lines.append(f"# TYPE {name} summary")
        lines.append(f"{name}_count{labels} {int(hist['count'])}")
        lines.append(f"{name}_sum{labels} {hist['mean'] * hist['count']}")
        lines.append(f"{name}{{{inner}{sep}stat=\"min\"}} {hist['min']}")
        lines.append(f"{name}{{{inner}{sep}stat=\"max\"}} {hist['max']}")

    return "\n".join(lines) + "\n"


def render_metrics(registry: Any) -> str:
    """Convenience: render a live MetricsRegistry directly."""
    return render_prometheus(registry.snapshot())
