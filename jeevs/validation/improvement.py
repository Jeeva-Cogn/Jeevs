"""Continuous-improvement reports — recommendations only, never auto-applied.

After deliveries, Jeevs generates improvement recommendations across several
dimensions. **These are advisory.** This module never modifies Jeevs: it emits
recommendations derived from the *real* delivery records, and operator approval
remains mandatory before any change. Recommendations are grounded in what was
observed — no invented findings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jeevs.validation.harness import DeliveryRecord

REPORT_KINDS = (
    "engineering", "architecture", "prompt", "knowledge", "tool",
    "specialist_effectiveness", "failure_analysis", "risk_analysis",
    "cost_analysis", "time_analysis",
)


@dataclass(frozen=True, slots=True)
class ImprovementReport:
    kind: str
    recommendations: tuple[str, ...]
    evidence: dict[str, Any] = field(default_factory=dict)
    auto_apply: bool = False            # always False — operator approval required

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "recommendations": list(self.recommendations),
                "evidence": self.evidence, "auto_apply": self.auto_apply,
                "requires_operator_approval": True}


def _failed(records: list[DeliveryRecord]) -> list[DeliveryRecord]:
    return [r for r in records if r.state != "concluded"]


def generate_reports(records: list[DeliveryRecord]) -> dict[str, ImprovementReport]:
    """Produce advisory improvement reports from real delivery records."""
    reports: dict[str, ImprovementReport] = {}
    failures = _failed(records)
    no_report = [r for r in records if "No model backend configured" in r.notes]

    def add(kind: str, recs: list[str], **evidence: Any) -> None:
        reports[kind] = ImprovementReport(kind=kind, recommendations=tuple(recs),
                                          evidence=evidence)

    add("failure_analysis",
        ([f"{len(failures)}/{len(records)} deliveries did not conclude; "
          "review the run states below."] if failures else
         ["No delivery failures observed."]),
        failed=[r.spec for r in failures])

    add("engineering",
        (["Configure a model backend (ANTHROPIC_API_KEY) — Prime could plan "
          "but not generate, so no code was produced to review."]
         if no_report else
         ["Deliveries produced reports; review per-spec quality scores."]),
        deliveries_without_report=len(no_report))

    times = [r.execution_seconds for r in records]
    add("time_analysis",
        ([f"Average execution {sum(times) / len(times):.3f}s across "
          f"{len(records)} deliveries."] if times else ["No timing data."]),
        average_seconds=(sum(times) / len(times) if times else None))

    costs = [r.cost_units for r in records]
    add("cost_analysis",
        [f"Total recorded cost {sum(costs):.4f} units across {len(records)} "
         "deliveries (0 without a model backend)."],
        total_cost_units=sum(costs))

    for kind in ("architecture", "prompt", "knowledge", "tool",
                 "specialist_effectiveness", "risk_analysis"):
        add(kind,
            [f"No {kind.replace('_', ' ')} findings without completed, scored "
             "deliveries. Re-run with a model backend to gather evidence."])

    return reports
