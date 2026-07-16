"""Prime's escalation coordinator — the bridge to the operator's authority.

Every situation Prime may not resolve alone becomes an :class:`Escalation`:
plan approval, a governance ESCALATE verdict on a step, a budget extension,
or review of a Type 1 decision. The coordinator parks the work, surfaces the
question, and resumes exactly where execution stopped once a resolution
arrives.

The structural rule of this module: **Prime cannot resolve its own
escalations.** ``resolve()`` rejects any resolver identifying as Prime —
"Prime must never review its own decisions" is a raised exception, not a
guideline.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.metrics import CoreMetrics, MetricsRegistry
from jeevs.prime.state import Directive

PRIME_ACTOR = "prime"


class EscalationKind(StrEnum):
    PLAN_APPROVAL = "plan_approval"          # execute this plan?
    GOVERNANCE_ACTION = "governance_action"  # policy verdict ESCALATE on a step
    BUDGET_EXTENSION = "budget_extension"    # spend past the opened budget?
    DECISION_REVIEW = "decision_review"      # a Type 1 decision awaiting approval


class SelfResolutionError(RuntimeError):
    """Prime attempted to approve its own escalation."""


class UnknownEscalationError(KeyError):
    """Resolution attempted for an escalation id that does not exist."""


@dataclass(slots=True)
class Escalation:
    directive_id: str
    kind: EscalationKind
    summary: str
    detail: dict[str, Any] = field(default_factory=dict)
    escalation_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    raised_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    resolved: bool = False
    approved: bool | None = None
    resolver: str = ""
    resolution_note: str = ""
    _settled: asyncio.Event = field(default_factory=asyncio.Event, repr=False)


class EscalationCoordinator:
    """Raises, tracks, and settles escalations."""

    def __init__(self, bus: EventBus, metrics: MetricsRegistry) -> None:
        self._bus = bus
        self._metrics = metrics
        self._escalations: dict[str, Escalation] = {}

    async def raise_escalation(
        self, directive: Directive, kind: EscalationKind,
        summary: str, detail: dict[str, Any] | None = None,
    ) -> Escalation:
        escalation = Escalation(
            directive_id=directive.directive_id,
            kind=kind,
            summary=summary,
            detail=dict(detail or {}),
        )
        self._escalations[escalation.escalation_id] = escalation
        directive.escalation_ids.append(escalation.escalation_id)
        self._metrics.count(CoreMetrics.ESCALATIONS_TOTAL, labels={"kind": kind.value})
        await self._bus.publish(Event(
            CoreEvents.ESCALATION_RAISED, EventCategory.GOVERNANCE,
            {"escalation_id": escalation.escalation_id, "kind": kind.value,
             "summary": summary},
            source="prime", correlation_id=directive.directive_id,
        ))
        return escalation

    async def wait(self, escalation: Escalation) -> bool:
        """Block until the operator settles the escalation; True = approved."""
        await escalation._settled.wait()
        return bool(escalation.approved)

    def resolve(self, escalation_id: str, *, approved: bool,
                resolver: str, note: str = "") -> Escalation:
        """Settle an escalation on the operator's authority.

        Rejects Prime as resolver — approval must come from outside the
        component that asked for it."""
        if resolver.strip().lower().startswith(PRIME_ACTOR):
            raise SelfResolutionError(
                "Prime cannot resolve its own escalations; resolution requires "
                "the operator's authority"
            )
        try:
            escalation = self._escalations[escalation_id]
        except KeyError:
            raise UnknownEscalationError(escalation_id) from None
        if escalation.resolved:
            return escalation  # idempotent: first resolution stands
        escalation.resolved = True
        escalation.approved = approved
        escalation.resolver = resolver
        escalation.resolution_note = note
        escalation._settled.set()
        self._bus.publish_soon(Event(
            CoreEvents.ESCALATION_RESOLVED, EventCategory.GOVERNANCE,
            {"escalation_id": escalation_id, "approved": approved,
             "resolver": resolver},
            source="prime", correlation_id=escalation.directive_id,
        ))
        return escalation

    def pending(self, directive_id: str | None = None) -> list[Escalation]:
        return [
            e for e in self._escalations.values()
            if not e.resolved
            and (directive_id is None or e.directive_id == directive_id)
        ]

    def get(self, escalation_id: str) -> Escalation:
        try:
            return self._escalations[escalation_id]
        except KeyError:
            raise UnknownEscalationError(escalation_id) from None
