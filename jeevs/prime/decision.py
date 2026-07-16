"""Prime's decision engine — the decision framework, executable.

Implements `knowledge/dna/decision-framework.md` faithfully: decisions are
classified Type 1 (one-way door) or Type 2 (reversible); Type 1 requires
operator approval — Prime records a recommendation but never self-approves
(enforced downstream: the escalation coordinator rejects Prime as a
resolver). Genuine ties resolve through the standing tie-breaker ladder, and
a tie surviving the whole ladder resolves alphabetically, exactly as the
framework prescribes.

Every decision is an immutable :class:`PrimeDecision` appended to the
directive's record — the audit trail appends, never edits.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum, StrEnum

from jeevs.governance import RiskLevel


class DecisionType(StrEnum):
    ONE_WAY = "type_1"     # full ceremony: recorded, operator-approved
    REVERSIBLE = "type_2"  # decide now, disclose in the record, move on


class LadderCriterion(IntEnum):
    """The tie-breaker ladder, in standing priority order."""

    CORRECTNESS = 1
    SECURITY = 2
    SIMPLICITY = 3
    REVERSIBILITY = 4
    BORING = 5
    USER_PREFERENCE = 6


LADDER: tuple[LadderCriterion, ...] = tuple(LadderCriterion)


@dataclass(frozen=True, slots=True)
class DecisionOption:
    """One real option with honest scores (0.0–1.0) per ladder criterion.

    Missing criteria score 0.5 (no evidence either way) — silence must not
    beat a measured weakness."""

    label: str
    summary: str
    scores: Mapping[LadderCriterion, float] = field(default_factory=dict)

    def score(self, criterion: LadderCriterion) -> float:
        return self.scores.get(criterion, 0.5)


@dataclass(frozen=True, slots=True)
class DecisionSignals:
    """The classification inputs — the one-way-door tests from the framework."""

    irreversible: bool = False
    published_contract_change: bool = False
    new_core_dependency: bool = False
    user_visible_tradeoff: bool = False
    max_risk: RiskLevel = RiskLevel.LOW


@dataclass(frozen=True, slots=True)
class PrimeDecision:
    question: str
    decision_type: DecisionType
    chosen: str
    reason: str
    requires_approval: bool
    options: tuple[str, ...]
    decision_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    decided_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class DecisionEngine:
    """Classification plus ladder-based choice."""

    def __init__(self, escalation_threshold: RiskLevel) -> None:
        self.escalation_threshold = escalation_threshold

    def classify(self, signals: DecisionSignals) -> DecisionType:
        if (
            signals.irreversible
            or signals.published_contract_change
            or signals.new_core_dependency
            or signals.user_visible_tradeoff
            or signals.max_risk >= self.escalation_threshold
        ):
            return DecisionType.ONE_WAY
        return DecisionType.REVERSIBLE

    def choose(
        self,
        question: str,
        options: tuple[DecisionOption, ...],
        signals: DecisionSignals,
    ) -> PrimeDecision:
        """Pick among real options by the ladder; record the deciding rung."""
        if not options:
            raise ValueError(f"decision {question!r} offered no options")
        decision_type = self.classify(signals)

        survivors = list(options)
        reason = ""
        for criterion in LADDER:
            if len(survivors) == 1:
                break
            best = max(option.score(criterion) for option in survivors)
            narrowed = [o for o in survivors if o.score(criterion) >= best - 1e-9]
            if len(narrowed) < len(survivors):
                reason = f"decided by {criterion.name.lower()}"
            survivors = narrowed
        if len(survivors) > 1:
            survivors.sort(key=lambda o: o.label)
            reason = "genuinely indifferent after the full ladder; alphabetical"
        chosen = survivors[0]
        if not reason:
            reason = "single option"

        return PrimeDecision(
            question=question,
            decision_type=decision_type,
            chosen=chosen.label,
            reason=f"{reason}: {chosen.summary}" if chosen.summary else reason,
            requires_approval=decision_type is DecisionType.ONE_WAY,
            options=tuple(option.label for option in options),
        )
