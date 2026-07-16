"""Objective intake model — what Prime receives and how it understands it.

An :class:`Objective` is the operator's statement of work: what to achieve
(``statement``), how success will be judged (``success_criteria`` — these
become verification claims), the boundaries (``constraints``), and the
declared decomposition (``work_items``). Prime plans strictly from what the
objective declares plus what the advisor can responsibly infer — a missing
requirement produces a clarification question, never an invention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum

from jeevs.governance import RiskLevel
from jeevs.routing import TaskClass


class IntentKind(StrEnum):
    """What the operator fundamentally wants."""

    BUILD = "build"              # create new capability
    FIX = "fix"                  # restore intended behavior
    IMPROVE = "improve"          # make existing capability better
    INVESTIGATE = "investigate"  # answer a question with evidence
    OPERATE = "operate"          # run/deploy/maintain something


class ComplexityTier(IntEnum):
    """Drives ceremony: reporting depth and how hard planning scrutinizes."""

    TRIVIAL = 1    # one low-risk step
    STANDARD = 2   # a handful of steps, single workflow
    COMPLEX = 3    # a large DAG, multiple concerns
    PROGRAM = 4    # beyond one workflow; split before executing


@dataclass(frozen=True, slots=True)
class WorkItem:
    """One declared unit of work inside an objective.

    Mirrors :class:`jeevs.workflow.StepSpec` deliberately — planning converts
    items to steps 1:1 — but adds what the OS needs *before* execution:
    a declared ``risk`` (governance judges each step by it) and token
    expectations (estimation inputs; config defaults apply when omitted).
    """

    item_id: str
    description: str
    task_class: TaskClass
    depends_on: tuple[str, ...] = ()
    gate: str | None = None
    risk: RiskLevel = RiskLevel.MEDIUM
    expected_context_tokens: int | None = None
    expected_output_tokens: int | None = None
    optional: bool = False


@dataclass(frozen=True, slots=True)
class Objective:
    """The operator's statement of work, as structured as they can make it."""

    statement: str
    success_criteria: tuple[str, ...] = ()
    work_items: tuple[WorkItem, ...] = ()
    constraints: tuple[str, ...] = ()
    project: str = ""
    requester: str = "operator"
    kind: IntentKind | None = None  # optional hint; the advisor infers if absent


@dataclass(frozen=True, slots=True)
class IntentAssessment:
    """The advisor's understanding of an objective.

    ``clarifications`` non-empty means Prime must ask, not act: each entry is
    a specific question whose answer unblocks planning.
    """

    kind: IntentKind
    complexity: ComplexityTier
    clarifications: tuple[str, ...] = ()
    rationale: str = ""

    @property
    def clear(self) -> bool:
        return not self.clarifications


def classify_complexity(items: tuple[WorkItem, ...]) -> ComplexityTier:
    """Deterministic tiering from the declared decomposition."""
    count = len(items)
    max_risk = max((item.risk for item in items), default=RiskLevel.LOW)
    if count <= 1 and max_risk <= RiskLevel.MEDIUM:
        return ComplexityTier.TRIVIAL
    if count <= 5:
        return ComplexityTier.STANDARD
    if count <= 20:
        return ComplexityTier.COMPLEX
    return ComplexityTier.PROGRAM


def infer_kind(objective: Objective) -> IntentKind:
    """Conservative inference when the objective carries no kind hint:

    judged from the declared work, never from guessing at prose."""
    if objective.kind is not None:
        return objective.kind
    classes = {item.task_class for item in objective.work_items}
    if TaskClass.CODE_GENERATION in classes:
        return IntentKind.BUILD
    if TaskClass.CODE_REVIEW in classes:
        return IntentKind.IMPROVE
    return IntentKind.INVESTIGATE
