"""The controlled improvement framework — nothing updates automatically.

Completed project → lessons learned → engineering review → **approval** →
knowledge/skill update proposals → version increment. Every stage is a
recorded state transition; the terminal artifact is a *proposal* (target
file, new content, version bump) that a human applies through normal
review — this framework has no write access to ``knowledge/`` or
``skills/`` by construction, and the approver may never be Prime or the
framework itself.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class ImprovementState(StrEnum):
    DRAFT = "draft"                    # lessons captured, unreviewed
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROPOSED = "proposed"              # update proposals generated


class SelfApprovalError(RuntimeError):
    """Prime and the intelligence layer cannot approve improvements."""


class ImprovementStateError(RuntimeError):
    """A transition the improvement lifecycle does not permit."""


@dataclass(frozen=True, slots=True)
class Lesson:
    """One lesson from a completed project, tied to its evidence."""

    statement: str                     # what was learned
    evidence: str                      # the observation/report backing it
    affected: tuple[str, ...]          # skill ids or knowledge paths


@dataclass(frozen=True, slots=True)
class UpdateProposal:
    """A concrete, reviewable change — never auto-applied."""

    target: str                        # e.g. "skills/query-optimization"
    kind: str                          # "skill" | "knowledge"
    current_version: str
    proposed_version: str              # computed increment
    rationale: str
    proposed_change: str               # the change, described precisely


@dataclass(slots=True)
class ImprovementCase:
    project: str
    directive_ids: tuple[str, ...]
    lessons: tuple[Lesson, ...]
    case_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: ImprovementState = ImprovementState.DRAFT
    reviewer: str = ""
    review_notes: str = ""
    decided_at: datetime | None = None
    proposals: tuple[UpdateProposal, ...] = ()


def next_version(version: str, *, significant: bool) -> str:
    """Minor bump for guidance changes, patch for corrections."""
    major, minor, patch = (int(part) for part in version.split("."))
    if significant:
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


class ImprovementPipeline:
    """The lifecycle holder; every transition validated and recorded."""

    def __init__(self) -> None:
        self._cases: dict[str, ImprovementCase] = {}

    def open_case(self, project: str, directive_ids: tuple[str, ...],
                  lessons: tuple[Lesson, ...]) -> ImprovementCase:
        if not lessons:
            raise ImprovementStateError("a case needs at least one lesson")
        for lesson in lessons:
            if not lesson.evidence.strip():
                raise ImprovementStateError(
                    f"lesson without evidence: {lesson.statement!r}"
                )
        case = ImprovementCase(project=project, directive_ids=directive_ids,
                               lessons=lessons)
        self._cases[case.case_id] = case
        return case

    def submit_for_review(self, case_id: str) -> ImprovementCase:
        case = self._get(case_id, ImprovementState.DRAFT)
        case.state = ImprovementState.UNDER_REVIEW
        return case

    def decide(self, case_id: str, *, approved: bool, reviewer: str,
               notes: str = "") -> ImprovementCase:
        if reviewer.strip().lower().startswith(("prime", "intelligence")):
            raise SelfApprovalError(
                "improvements are approved by the operator's engineering "
                "review — never by Prime or the intelligence layer"
            )
        case = self._get(case_id, ImprovementState.UNDER_REVIEW)
        case.state = (ImprovementState.APPROVED if approved
                      else ImprovementState.REJECTED)
        case.reviewer = reviewer
        case.review_notes = notes
        case.decided_at = datetime.now(UTC)
        return case

    def generate_proposals(
        self, case_id: str,
        current_versions: dict[str, str],
        *, significant: bool = False,
    ) -> tuple[UpdateProposal, ...]:
        """APPROVED → concrete update proposals with version increments.

        ``current_versions`` maps each affected target to its live version
        (from the skill library / knowledge tree) so increments are computed
        from reality, never guessed."""
        case = self._get(case_id, ImprovementState.APPROVED)
        proposals = []
        for lesson in case.lessons:
            for target in lesson.affected:
                current = current_versions.get(target)
                if current is None:
                    raise ImprovementStateError(
                        f"no current version known for target {target!r}"
                    )
                proposals.append(UpdateProposal(
                    target=target,
                    kind="skill" if target.startswith("skills/") or "/" not in target
                         else "knowledge",
                    current_version=current,
                    proposed_version=next_version(current, significant=significant),
                    rationale=f"{lesson.statement} (evidence: {lesson.evidence})",
                    proposed_change=lesson.statement,
                ))
        case.proposals = tuple(proposals)
        case.state = ImprovementState.PROPOSED
        return case.proposals

    def _get(self, case_id: str, expected: ImprovementState) -> ImprovementCase:
        try:
            case = self._cases[case_id]
        except KeyError:
            raise ImprovementStateError(f"unknown case {case_id!r}") from None
        if case.state is not expected:
            raise ImprovementStateError(
                f"case {case_id} is {case.state.value}; expected {expected.value}"
            )
        return case

    def cases(self) -> tuple[ImprovementCase, ...]:
        return tuple(self._cases.values())
