"""Delivery history and benchmark trends.

Stores :class:`DeliveryRecord`s and compares deliveries over time — the
historical trend view the phase asks for. It reports only what was recorded;
it computes deltas and averages, never fabricated targets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jeevs.validation.harness import DeliveryRecord

_NUMERIC = ("execution_seconds", "tokens", "cost_units", "confidence",
            "requirement_coverage")


@dataclass(slots=True)
class BenchmarkHistory:
    records: list[DeliveryRecord] = field(default_factory=list)

    def record(self, delivery: DeliveryRecord) -> None:
        self.records.append(delivery)

    def trend(self, metric: str) -> list[tuple[str, float | None]]:
        """(spec, value) for a metric across every recorded delivery, in order."""
        if metric not in _NUMERIC:
            raise ValueError(f"unknown metric {metric!r} (numeric: {_NUMERIC})")
        return [(r.spec, getattr(r, metric)) for r in self.records]

    def compare_latest(self, metric: str) -> dict[str, Any]:
        """Latest value vs. the previous delivery's — the delta and direction."""
        series = [(s, v) for s, v in self.trend(metric) if v is not None]
        if len(series) < 2:
            return {"metric": metric, "delta": None,
                    "note": "need at least two scored deliveries to compare"}
        (_, prev), (spec, latest) = series[-2], series[-1]
        return {"metric": metric, "spec": spec, "previous": prev,
                "latest": latest, "delta": latest - prev,
                "direction": ("up" if latest > prev
                              else "down" if latest < prev else "flat")}

    def average(self, metric: str) -> float | None:
        values = [v for _, v in self.trend(metric) if v is not None]
        return sum(values) / len(values) if values else None

    def summary(self) -> dict[str, Any]:
        states: dict[str, int] = {}
        for r in self.records:
            states[r.state] = states.get(r.state, 0) + 1
        return {
            "deliveries": len(self.records),
            "by_state": states,
            "averages": {m: self.average(m) for m in _NUMERIC},
        }
