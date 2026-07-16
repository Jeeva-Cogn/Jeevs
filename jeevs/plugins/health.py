"""Plugin health — every capability call observed, per plugin.

The runtime records each dispatch here: availability, failures, latency,
retries, and success rate are computed properties of the observations, not
self-reported claims. Health is what routing, intelligence, and operators
read to decide whether a plugin can be trusted with the next call.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(slots=True)
class PluginHealth:
    plugin_id: str
    version: str
    available: bool = True                  # False: registered but unusable
    calls: int = 0
    failures: int = 0
    retries: int = 0
    total_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    last_error: str = ""
    last_used_at: datetime | None = None

    @property
    def success_rate(self) -> float:
        return (self.calls - self.failures) / self.calls if self.calls else 1.0

    @property
    def mean_latency_ms(self) -> float:
        return self.total_latency_ms / self.calls if self.calls else 0.0

    @property
    def reliability(self) -> str:
        """Coarse operational verdict for dashboards."""
        if not self.available:
            return "unavailable"
        if self.calls == 0:
            return "unproven"
        if self.success_rate >= 0.99:
            return "reliable"
        if self.success_rate >= 0.9:
            return "degraded"
        return "unreliable"


class HealthTracker:
    """Aggregates observations per plugin; snapshot is JSON-safe."""

    def __init__(self) -> None:
        self._health: dict[str, PluginHealth] = {}

    def register(self, plugin_id: str, version: str, *, available: bool = True) -> None:
        self._health[plugin_id] = PluginHealth(plugin_id, version, available=available)

    def observe(self, plugin_id: str, *, ok: bool, latency_ms: float,
                error: str = "", retried: bool = False) -> None:
        health = self._health[plugin_id]
        health.calls += 1
        health.total_latency_ms += latency_ms
        health.max_latency_ms = max(health.max_latency_ms, latency_ms)
        health.last_used_at = datetime.now(UTC)
        if retried:
            health.retries += 1
        if not ok:
            health.failures += 1
            health.last_error = error

    def get(self, plugin_id: str) -> PluginHealth:
        return self._health[plugin_id]

    def snapshot(self) -> dict[str, dict[str, object]]:
        return {
            plugin_id: {
                "version": h.version,
                "available": h.available,
                "reliability": h.reliability,
                "calls": h.calls,
                "failures": h.failures,
                "retries": h.retries,
                "success_rate": round(h.success_rate, 4),
                "mean_latency_ms": round(h.mean_latency_ms, 2),
                "max_latency_ms": round(h.max_latency_ms, 2),
                "last_error": h.last_error,
                "last_used_at": h.last_used_at.isoformat() if h.last_used_at else None,
            }
            for plugin_id, h in sorted(self._health.items())
        }


class CallTimer:
    """Context helper the runtime uses around each dispatch."""

    def __init__(self) -> None:
        self._started = time.monotonic()

    @property
    def elapsed_ms(self) -> float:
        return (time.monotonic() - self._started) * 1000
