"""Run a project spec through Prime and record the honest outcome.

This harness does not fabricate a delivery. It submits the spec to Prime, waits
for a real result, and records what actually happened: the run state, wall-clock
time, and — where a model backend is present — tokens, cost, and confidence
from the real report. Qualitative scores (architecture/code/security quality)
are **not invented**: they are recorded as ``None`` with an honest note unless a
completed build and a scorer produced them. Without a model API key, Prime can
plan and delegate but cannot generate, and the record says so plainly.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.prime import Objective
from jeevs.validation.specs import ProjectSpec

# Qualitative dimensions a real, scored delivery would rate. Left unscored
# (None) here rather than fabricated — honesty over a fake number.
QUALITATIVE_METRICS = (
    "architecture_quality", "code_quality", "security", "performance",
    "reliability", "documentation", "testing", "review_accuracy",
)


@dataclass(frozen=True, slots=True)
class DeliveryRecord:
    spec: str
    level: int
    state: str
    outcome: str
    requirements: int
    criteria: int
    execution_seconds: float
    tokens: int
    cost_units: float
    confidence: float | None
    requirement_coverage: float | None      # None = not measurable (no build)
    scored: dict[str, float | None]
    notes: str
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {
            "spec": self.spec, "level": self.level, "state": self.state,
            "outcome": self.outcome, "requirements": self.requirements,
            "criteria": self.criteria,
            "execution_seconds": self.execution_seconds, "tokens": self.tokens,
            "cost_units": self.cost_units, "confidence": self.confidence,
            "requirement_coverage": self.requirement_coverage,
            "scored": self.scored, "notes": self.notes, "at": self.at,
        }


async def run_delivery(platform: Any, spec: ProjectSpec, *,
                       telemetry: Any | None = None) -> DeliveryRecord:
    """Submit ``spec`` to Prime, wait, and record the honest result."""
    objective = Objective(
        statement=spec.summary,
        success_criteria=spec.success_criteria or ("The request is delivered.",),
        requester="validation-harness",
    )
    start = time.perf_counter()
    submission = platform.submit(objective)
    try:
        status = await platform.wait(submission.submission_id)
    except Exception as exc:  # noqa: BLE001 — record failures honestly
        status = {"state": "failed", "error": str(exc)}
    elapsed = time.perf_counter() - start

    state = status.get("state", "unknown")
    outcome = status.get("outcome", status.get("error", ""))
    report = platform.submission_report(submission.submission_id)

    confidence: float | None = None
    coverage: float | None = None
    tokens = 0
    cost = 0.0
    if report is not None:
        confidence = report.get("confidence")
        # Coverage = fraction of success criteria the report marks verified.
        verified = report.get("verified_criteria")
        if isinstance(verified, list) and spec.success_criteria:
            coverage = len(verified) / len(spec.success_criteria)
    if telemetry is not None:
        from jeevs.observability import cost_analytics
        cost_data = cost_analytics(telemetry.snapshot())
        tokens = int(cost_data["total_tokens"])
        cost = cost_data["total_cost_units"]

    has_model = getattr(platform, "providers", None) is not None
    if not has_model:
        notes = ("No model backend configured (ANTHROPIC_API_KEY unset): Prime "
                 "ran the directive pipeline and reached state "
                 f"{state!r}, but generation was unavailable, so no code was "
                 "produced. Quality metrics are left unscored, not fabricated.")
    elif report is None:
        notes = ("No engineering report produced — Prime did not complete a "
                 "delivery.")
    else:
        notes = "Delivery completed with a model backend; metrics from the report."

    return DeliveryRecord(
        spec=spec.name, level=spec.level, state=state, outcome=str(outcome),
        requirements=len(spec.requirements), criteria=len(spec.success_criteria),
        execution_seconds=elapsed, tokens=tokens, cost_units=cost,
        confidence=confidence, requirement_coverage=coverage,
        scored={m: None for m in QUALITATIVE_METRICS}, notes=notes,
    )
