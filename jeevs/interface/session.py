"""Prime conversational session — one user talking to Prime.

Composes the frozen platform surface (submit / status / events / escalations)
into a conversational session: it records the dialogue, submits requests to
Prime as objectives, projects the live event stream into a timeline and a
progress tree, surfaces approval requests, and supports interrupt. It never
talks to specialists directly — only to Prime — and it adds no behaviour to
the platform; it observes and presents.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from jeevs.interface.personality import acknowledge, narrate_phase
from jeevs.prime import Objective

if TYPE_CHECKING:
    from jeevs.platform import JeevsPlatform

_DEFAULT_CRITERION = "The request is addressed and verified."


@dataclass(frozen=True, slots=True)
class Turn:
    role: str                       # "user" | "prime"
    text: str
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    submission_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"role": self.role, "text": self.text, "at": self.at,
                "submission_id": self.submission_id}


@dataclass(frozen=True, slots=True)
class TimelineItem:
    sequence: int
    name: str
    category: str
    correlation_id: str | None
    at: str

    def as_dict(self) -> dict[str, Any]:
        return {"sequence": self.sequence, "name": self.name,
                "category": self.category,
                "correlation_id": self.correlation_id, "at": self.at}


class PrimeSession:
    """A conversation with Prime over one platform."""

    def __init__(self, platform: JeevsPlatform, *, requester: str = "user"
                 ) -> None:
        self._platform = platform
        self._requester = requester
        self.history: list[Turn] = []
        self._submissions: list[str] = []

    # -- conversation ----------------------------------------------------------

    def greet(self) -> Turn:
        from jeevs.interface.personality import GREETING
        turn = Turn(role="prime", text=GREETING)
        self.history.append(turn)
        return turn

    def say(self, text: str, *, success_criteria: tuple[str, ...] = (),
            project: str = "") -> str:
        """Send a request to Prime. Returns the submission id.

        Records the user's turn and Prime's plan-first acknowledgement, then
        submits the objective to Prime through the frozen platform API."""
        self.history.append(Turn(role="user", text=text))
        objective = Objective(
            statement=text,
            success_criteria=success_criteria or (_DEFAULT_CRITERION,),
            project=project,
            requester=self._requester,
        )
        submission = self._platform.submit(objective)
        self._submissions.append(submission.submission_id)
        self.history.append(Turn(role="prime", text=acknowledge(text),
                                 submission_id=submission.submission_id))
        return submission.submission_id

    def submissions(self) -> list[str]:
        return list(self._submissions)

    # -- live status -----------------------------------------------------------

    def status(self, submission_id: str) -> dict[str, Any]:
        return self._platform.submission_status(submission_id)

    def narration(self, submission_id: str) -> str:
        """A one-line, human-facing progress note for a submission."""
        return narrate_phase(self.status(submission_id).get("phase"))

    async def wait(self, submission_id: str) -> dict[str, Any]:
        return await self._platform.wait(submission_id)

    async def interrupt(self, submission_id: str) -> bool:
        """Cancel a running submission. Returns True if it was cancelled."""
        submission = self._platform.submissions.get(submission_id)
        if submission is None or submission.task is None:
            return False
        if submission.task.done():
            return False
        submission.task.cancel()
        return True

    # -- timeline / progress projection ---------------------------------------

    def timeline(self, *, after_sequence: int = 0,
                 limit: int = 200) -> list[TimelineItem]:
        """Project the platform's live event stream into an ordered timeline."""
        events = self._platform.events.recent(
            after_sequence=after_sequence, limit=limit)
        return [
            TimelineItem(sequence=e.sequence, name=e.name, category=e.category,
                         correlation_id=e.correlation_id, at=e.received_at)
            for e in events
        ]

    def progress_tree(self, *, limit: int = 500) -> dict[str, list[str]]:
        """Group live events by directive (correlation id) → a progress tree.

        Keys are directive ids (or ``"platform"`` for uncorrelated events);
        values are the ordered event names under each."""
        tree: dict[str, list[str]] = {}
        for item in self.timeline(limit=limit):
            key = item.correlation_id or "platform"
            tree.setdefault(key, []).append(item.name)
        return tree

    # -- approvals -------------------------------------------------------------

    def pending_approvals(self) -> list[dict[str, Any]]:
        return self._platform.pending_escalations()

    def approve(self, escalation_id: str, *, note: str = "") -> dict[str, Any]:
        return self._platform.resolve_escalation(
            escalation_id, approved=True, resolver=self._requester, note=note)

    def reject(self, escalation_id: str, *, note: str = "") -> dict[str, Any]:
        return self._platform.resolve_escalation(
            escalation_id, approved=False, resolver=self._requester, note=note)
