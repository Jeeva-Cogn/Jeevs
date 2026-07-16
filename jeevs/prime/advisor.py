"""The Advisor — Prime's single seam to judgment.

Everything deterministic about Prime (state machine, budgets, retries,
gates, escalation) lives in the engines. The two genuinely judgment-shaped
operations — understanding an objective and drafting its decomposition —
flow through this one protocol, so model-backed cognition attaches in
exactly one place when the provider client lands (a routed
``CONVERSATION``/``DEEP_REASONING`` call in a later phase) without touching
any engine.

Phase 2 ships :class:`StructuredAdvisor`, the deterministic floor: it works
strictly from what the objective *declares* and asks for clarification
otherwise. This is the "no assumptions / never invent requirements" rule as
executable behavior — an advisor that cannot guess is the correct minimum,
not a stopgap.
"""

from __future__ import annotations

from typing import Protocol

from jeevs.prime.intent import (
    ComplexityTier,
    IntentAssessment,
    Objective,
    WorkItem,
    classify_complexity,
    infer_kind,
)


class AdvisorError(RuntimeError):
    """The objective's declared structure is internally inconsistent."""


class Advisor(Protocol):
    """Prime's judgment surface. Implementations must never fabricate:

    an assessment either understands the objective from its own content or
    returns the specific questions that would make it understandable."""

    async def assess(self, objective: Objective) -> IntentAssessment: ...

    async def draft(
        self, objective: Objective, assessment: IntentAssessment
    ) -> tuple[WorkItem, ...]:
        """Produce the work decomposition planning will turn into a DAG.

        Only called when ``assessment.clear`` — an unclear objective is
        clarified, not drafted."""
        ...


class StructuredAdvisor:
    """Deterministic advisor over fully declared objectives.

    Accepts objectives that carry explicit success criteria and work items;
    anything less yields clarification questions naming exactly what is
    missing. It never rewrites, reorders, or embellishes the declared work.
    """

    async def assess(self, objective: Objective) -> IntentAssessment:
        clarifications: list[str] = []
        if not objective.statement.strip():
            clarifications.append("State the objective: what should exist or change?")
        if not objective.success_criteria:
            clarifications.append(
                "State the success criteria: which verifiable facts mean this "
                "objective is done? Each becomes a verification claim."
            )
        if not objective.work_items:
            clarifications.append(
                "Declare the work items (id, description, task class, "
                "dependencies, gate, risk). Model-assisted decomposition is "
                "not yet attached; Prime will not invent a breakdown."
            )
        kind = infer_kind(objective)
        complexity = (
            classify_complexity(objective.work_items)
            if objective.work_items
            else ComplexityTier.STANDARD
        )
        rationale = (
            f"{len(objective.work_items)} declared work item(s), "
            f"{len(objective.success_criteria)} success criteria"
        )
        return IntentAssessment(
            kind=kind,
            complexity=complexity,
            clarifications=tuple(clarifications),
            rationale=rationale,
        )

    async def draft(
        self, objective: Objective, assessment: IntentAssessment
    ) -> tuple[WorkItem, ...]:
        if not assessment.clear:
            raise AdvisorError("draft() called on an objective needing clarification")
        ids = [item.item_id for item in objective.work_items]
        if len(ids) != len(set(ids)):
            raise AdvisorError(f"duplicate work item ids in objective: {sorted(ids)}")
        known = set(ids)
        for item in objective.work_items:
            missing = set(item.depends_on) - known
            if missing:
                raise AdvisorError(
                    f"work item {item.item_id!r} depends on unknown items {sorted(missing)}"
                )
        return objective.work_items
