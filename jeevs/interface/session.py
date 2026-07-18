"""Prime conversational session — one user talking to Prime.

Composes the frozen platform surface (submit / status / events / escalations)
into a conversational session: it records the dialogue, submits requests to
Prime as objectives, projects the live event stream into a timeline and a
progress tree, surfaces approval requests, and supports interrupt. It never
talks to specialists directly — only to Prime — and it adds no behaviour to
the platform; it observes and presents.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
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
        self._current: str = ""              # the focused submission id
        self._repo_bundle: Any = None        # attached RepositoryBundle

    # -- conversation ----------------------------------------------------------

    def greet(self) -> Turn:
        from jeevs.interface.personality import GREETING
        turn = Turn(role="prime", text=GREETING)
        self.history.append(turn)
        return turn

    def say(self, text: str, *, success_criteria: tuple[str, ...] = (),
            project: str = "", include_repository: bool = False) -> str:
        """Send a request to Prime. Returns the submission id.

        Records the user's turn and Prime's plan-first acknowledgement, then
        submits the objective to Prime through the frozen platform API. When
        ``include_repository`` is set and a repository is attached, the packed
        code map/tree summary is passed to Prime as a constraint so Prime works
        with real repository context."""
        self.history.append(Turn(role="user", text=text))
        constraints: tuple[str, ...] = ()
        if include_repository and self._repo_bundle is not None:
            constraints = (self._repository_note(),)
        objective = Objective(
            statement=text,
            success_criteria=success_criteria or (_DEFAULT_CRITERION,),
            project=project,
            requester=self._requester,
            constraints=constraints,
        )
        submission = self._platform.submit(objective)
        self._submissions.append(submission.submission_id)
        self._current = submission.submission_id
        self.history.append(Turn(role="prime", text=acknowledge(text),
                                 submission_id=submission.submission_id))
        return submission.submission_id

    def new_goal(self, text: str, **kwargs: Any) -> str:
        """Start a fresh goal — clears the current focus, keeps history."""
        self._current = ""
        return self.say(text, **kwargs)

    def clear_goal(self) -> None:
        """Drop the current-goal focus (does not cancel a running submission)."""
        self._current = ""

    def current_goal(self) -> dict[str, Any] | None:
        """The focused submission's status, or None if no goal is active."""
        if not self._current:
            return None
        return self.status(self._current)

    def resume(self, submission_id: str = "") -> dict[str, Any]:
        """Re-focus a submission and report its current status.

        Honest: Prime has no mid-run resume — a finished or failed run is not
        restarted. ``resume`` re-attaches the session's focus and re-reports the
        real state so the user can continue the conversation from it."""
        sid = submission_id or self._current
        if not sid:
            raise ValueError("no submission to resume")
        self._current = sid
        return self.status(sid)

    def submissions(self) -> list[str]:
        return list(self._submissions)

    def session_summary(self) -> dict[str, Any]:
        """A concise summary of the whole session for a senior-lead recap."""
        states: dict[str, int] = {}
        for sid in self._submissions:
            try:
                state = self.status(sid).get("state", "unknown")
            except KeyError:
                state = "unknown"
            states[state] = states.get(state, 0) + 1
        return {
            "goals": len(self._submissions),
            "turns": len(self.history),
            "states": states,
            "current": self._current or None,
            "pending_approvals": len(self.pending_approvals()),
            "repository_attached": self._repo_bundle is not None,
        }

    async def stream_narration(self, submission_id: str = "", *,
                               poll_seconds: float = 0.05, max_polls: int = 200
                               ) -> AsyncIterator[str]:
        """Yield human-facing phase updates as a submission progresses.

        A real streaming reply built on the frozen status API: it polls until
        the submission concludes/fails, yielding a new line only when the phase
        changes (so the user sees live progress, not noise)."""
        import asyncio
        sid = submission_id or self._current
        last = None
        for _ in range(max_polls):
            status = self.status(sid)
            line = narrate_phase(status.get("phase"))
            if line != last:
                last = line
                yield line
            if status.get("state") in ("concluded", "failed"):
                return
            await asyncio.sleep(poll_seconds)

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

    # -- repository context (contextpack integration) -------------------------

    def attach_repository(self, root: Any, *, token_budget: int = 100_000
                          ) -> dict[str, Any]:
        """Pack a repository with contextpack and attach it as Prime's context.

        Prime then works with a token-budgeted bundle: code map + tree,
        caches/binaries/oversized noise excluded, and secrets redacted before
        anything leaves the tree. Returns a summary of what was packed."""
        from pathlib import Path

        from jeevs.contextpack import PackOptions, pack_repository
        bundle = pack_repository(
            Path(root), PackOptions(token_budget=token_budget))
        self._repo_bundle = bundle
        summary = self.repository_context()
        assert summary is not None
        return summary

    def repository_context(self) -> dict[str, Any] | None:
        """Summary of the attached repository bundle, or None."""
        if self._repo_bundle is None:
            return None
        bundle = self._repo_bundle
        return {
            "root": bundle.root,
            "files": len(bundle.files),
            "tokens": bundle.total_tokens,
            "truncated": bundle.truncated,
            "redacted_files": sum(1 for f in bundle.files if f.redacted),
            "modules": len(bundle.code_map),
        }

    def _repository_note(self) -> str:
        bundle = self._repo_bundle
        modules = ", ".join(m.path for m in bundle.code_map[:12])
        return (f"Repository context: {len(bundle.files)} files "
                f"(~{bundle.total_tokens} tokens), key modules: {modules}"
                + ("…" if len(bundle.code_map) > 12 else ""))

    # -- orchestration visibility ---------------------------------------------

    def active_specialists(self, *, limit: int = 500) -> list[str]:
        """Which specialists Prime activated, from the live event stream.

        Reads ``prime.specialist.activated`` events (minus deactivations) — the
        real record of who Prime chose, without exposing specialist internals."""
        active: list[str] = []
        for event in self._platform.events.recent(limit=limit):
            name = event.payload.get("specialist")
            if not name:
                continue
            if event.name.endswith("specialist.activated") and name not in active:
                active.append(name)
            elif event.name.endswith("specialist.deactivated") and name in active:
                active.remove(name)
        return active

    def explain_selection(self) -> list[dict[str, str]]:
        """Explain why each active specialist was selected, from the org.

        Composes the frozen organization directory — mission and department —
        so Prime can say *why* it delegated, not just *that* it did."""
        org = self._platform.org
        explanations: list[dict[str, str]] = []
        by_name = {s.name: s for s in org.specialists()}
        for name in self.active_specialists():
            spec = by_name.get(name)
            if spec is None:
                explanations.append({"specialist": name, "why": "engaged"})
                continue
            placement = org.placement(spec.specialist_id)
            explanations.append({
                "specialist": spec.name,
                "department": placement.department.name,
                "why": spec.mission,
            })
        return explanations
