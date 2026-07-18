"""Multi-agent collaboration — real coordination between existing specialists.

The engineering organization already defines 35 single-responsibility
specialists (frozen). Collaboration never adds or duplicates a specialist;
it coordinates the ones that exist. Every reference to a specialist is
validated against the known set, so a delegation, review, or vote can only
name a real, single-responsibility specialist.

Primitives, each durable over the frozen KV layer:

- **Delegation** — a specialist hands a subtask to the specialist that owns
  the relevant responsibility, and the delegate accepts and completes it.
- **Peer review** — an author requests review; a reviewer records a verdict
  and comments.
- **Voting / consensus** — several specialists vote on a proposal; consensus
  is a quorum, and ties are resolved by a deterministic conflict rule.
- **Task ownership** — a claim registry giving each task exactly one owner,
  with release and transfer.
- **Collaborative planning** — several specialists contribute task specs
  that merge into one executable plan (via the autonomy planner).

Shared memory is provided by :class:`SharedWorkspace` over the tiered memory
manager, so collaborators read and write one namespace.
"""

from __future__ import annotations

import dataclasses
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from jeevs.autonomy import GoalPlanner, MemoryManager, StructuredDecomposer, TaskSpec
from jeevs.autonomy.planner import AutonomousPlan
from jeevs.persistence import KeyValueStore

_DELEGATION_NS = "collab-delegation"
_REVIEW_NS = "collab-review"
_VOTE_NS = "collab-vote"
_OWNERSHIP_NS = "collab-ownership"


class CollaborationError(ValueError):
    pass


class _SpecialistScope:
    """Validates that every named agent is a known, existing specialist."""

    def __init__(self, known: Iterable[str]) -> None:
        self._known = set(known)

    def require(self, specialist_id: str) -> str:
        if self._known and specialist_id not in self._known:
            raise CollaborationError(
                f"unknown specialist {specialist_id!r}; collaboration never "
                "invents specialists")
        return specialist_id


# -- delegation -----------------------------------------------------------------

class DelegationState(StrEnum):
    OFFERED = "offered"
    ACCEPTED = "accepted"
    COMPLETED = "completed"
    DECLINED = "declined"


@dataclass(frozen=True, slots=True)
class Delegation:
    delegation_id: str
    from_specialist: str
    to_specialist: str
    task: str
    state: str
    result: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Delegation:
        return cls(**d)


class DelegationRegistry:
    def __init__(self, kv: KeyValueStore, *, known_specialists: Iterable[str] = ()
                 ) -> None:
        self._kv = kv
        self._scope = _SpecialistScope(known_specialists)

    async def delegate(self, from_specialist: str, to_specialist: str,
                       task: str) -> Delegation:
        self._scope.require(from_specialist)
        self._scope.require(to_specialist)
        if from_specialist == to_specialist:
            raise CollaborationError("a specialist cannot delegate to itself")
        delegation = Delegation(
            delegation_id=uuid.uuid4().hex[:16], from_specialist=from_specialist,
            to_specialist=to_specialist, task=task,
            state=DelegationState.OFFERED)
        await self._save(delegation)
        return delegation

    async def respond(self, delegation_id: str, *, accept: bool) -> Delegation:
        d = await self._require(delegation_id)
        state = DelegationState.ACCEPTED if accept else DelegationState.DECLINED
        updated = Delegation(**{**d.as_dict(), "state": state})
        await self._save(updated)
        return updated

    async def complete(self, delegation_id: str, result: str) -> Delegation:
        d = await self._require(delegation_id)
        if d.state != DelegationState.ACCEPTED:
            raise CollaborationError(
                f"delegation {delegation_id!r} must be accepted before completion")
        updated = Delegation(**{**d.as_dict(),
                                "state": DelegationState.COMPLETED,
                                "result": result})
        await self._save(updated)
        return updated

    async def for_specialist(self, specialist_id: str) -> list[Delegation]:
        return [d for d in await self._all()
                if d.to_specialist == specialist_id
                or d.from_specialist == specialist_id]

    async def get(self, delegation_id: str) -> Delegation | None:
        doc = await self._kv.get(_DELEGATION_NS, delegation_id)
        return Delegation.from_dict(doc) if doc else None

    async def _require(self, delegation_id: str) -> Delegation:
        d = await self.get(delegation_id)
        if d is None:
            raise CollaborationError(f"no delegation {delegation_id!r}")
        return d

    async def _all(self) -> list[Delegation]:
        out = []
        for key in await self._kv.keys(_DELEGATION_NS):
            doc = await self._kv.get(_DELEGATION_NS, key)
            if doc:
                out.append(Delegation.from_dict(doc))
        return out

    async def _save(self, d: Delegation) -> None:
        await self._kv.put(_DELEGATION_NS, d.delegation_id, d.as_dict())


# -- peer review ----------------------------------------------------------------

class ReviewVerdict(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


@dataclass(frozen=True, slots=True)
class Review:
    review_id: str
    author: str
    reviewer: str
    subject: str
    verdict: str
    comments: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {**dataclasses.asdict(self), "comments": list(self.comments)}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Review:
        return cls(**{**d, "comments": tuple(d["comments"])})


class PeerReviewBoard:
    def __init__(self, kv: KeyValueStore, *, known_specialists: Iterable[str] = ()
                 ) -> None:
        self._kv = kv
        self._scope = _SpecialistScope(known_specialists)

    async def request(self, author: str, reviewer: str, subject: str) -> Review:
        self._scope.require(author)
        self._scope.require(reviewer)
        if author == reviewer:
            raise CollaborationError("a specialist cannot review its own work")
        review = Review(review_id=uuid.uuid4().hex[:16], author=author,
                        reviewer=reviewer, subject=subject,
                        verdict=ReviewVerdict.PENDING)
        await self._kv.put(_REVIEW_NS, review.review_id, review.as_dict())
        return review

    async def submit(self, review_id: str, *, approved: bool,
                     comments: tuple[str, ...] = ()) -> Review:
        doc = await self._kv.get(_REVIEW_NS, review_id)
        if doc is None:
            raise CollaborationError(f"no review {review_id!r}")
        verdict = (ReviewVerdict.APPROVED if approved
                   else ReviewVerdict.CHANGES_REQUESTED)
        updated = Review.from_dict({**doc, "verdict": verdict,
                                    "comments": list(comments)})
        await self._kv.put(_REVIEW_NS, review_id, updated.as_dict())
        return updated

    async def get(self, review_id: str) -> Review | None:
        doc = await self._kv.get(_REVIEW_NS, review_id)
        return Review.from_dict(doc) if doc else None


# -- voting / consensus ---------------------------------------------------------

# Conflict rule: given a tie among top options, pick a winner deterministically.
ConflictRule = Callable[[list[str]], str]


def preference_rule(preferred_order: list[str]) -> ConflictRule:
    """Break ties by a fixed preference ordering of options.

    The tied option that appears earliest in ``preferred_order`` wins; any
    option not listed sorts after the listed ones, then lexically — so the
    rule is always deterministic."""
    rank = {option: i for i, option in enumerate(preferred_order)}

    def rule(tied_options: list[str]) -> str:
        return min(tied_options,
                   key=lambda o: (rank.get(o, len(rank)), o))

    return rule


@dataclass(slots=True)
class Ballot:
    vote_id: str
    proposal: str
    options: tuple[str, ...]
    quorum: int
    votes: dict[str, str] = field(default_factory=dict)   # voter -> option
    closed: bool = False
    decision: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "vote_id": self.vote_id, "proposal": self.proposal,
            "options": list(self.options), "quorum": self.quorum,
            "votes": self.votes, "closed": self.closed, "decision": self.decision,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Ballot:
        return cls(vote_id=d["vote_id"], proposal=d["proposal"],
                   options=tuple(d["options"]), quorum=d["quorum"],
                   votes=d["votes"], closed=d["closed"], decision=d["decision"])


@dataclass(frozen=True, slots=True)
class ConsensusResult:
    reached: bool
    decision: str
    tally: dict[str, int]
    total_votes: int
    quorum: int


class ConsensusVote:
    def __init__(self, kv: KeyValueStore, *, known_specialists: Iterable[str] = (),
                 conflict_rule: ConflictRule | None = None) -> None:
        self._kv = kv
        self._scope = _SpecialistScope(known_specialists)
        self._conflict = conflict_rule or (lambda options: min(options))

    async def open(self, proposal: str, options: tuple[str, ...], *,
                   quorum: int) -> Ballot:
        if len(options) < 2:
            raise CollaborationError("a vote needs at least two options")
        ballot = Ballot(vote_id=uuid.uuid4().hex[:16], proposal=proposal,
                        options=options, quorum=quorum)
        await self._save(ballot)
        return ballot

    async def cast(self, vote_id: str, voter: str, option: str) -> Ballot:
        self._scope.require(voter)
        ballot = await self._require(vote_id)
        if ballot.closed:
            raise CollaborationError(f"vote {vote_id!r} is closed")
        if option not in ballot.options:
            raise CollaborationError(f"{option!r} is not a listed option")
        ballot.votes[voter] = option              # one vote per specialist
        await self._save(ballot)
        return ballot

    async def tally(self, vote_id: str) -> ConsensusResult:
        ballot = await self._require(vote_id)
        counts: dict[str, int] = {}
        for option in ballot.votes.values():
            counts[option] = counts.get(option, 0) + 1
        total = len(ballot.votes)
        if total < ballot.quorum or not counts:
            return ConsensusResult(False, "", counts, total, ballot.quorum)
        top = max(counts.values())
        leaders = sorted(o for o, c in counts.items() if c == top)
        decision = leaders[0] if len(leaders) == 1 else self._conflict(leaders)
        return ConsensusResult(True, decision, counts, total, ballot.quorum)

    async def close(self, vote_id: str) -> ConsensusResult:
        result = await self.tally(vote_id)
        ballot = await self._require(vote_id)
        ballot.closed = True
        ballot.decision = result.decision
        await self._save(ballot)
        return result

    async def _require(self, vote_id: str) -> Ballot:
        doc = await self._kv.get(_VOTE_NS, vote_id)
        if doc is None:
            raise CollaborationError(f"no vote {vote_id!r}")
        return Ballot.from_dict(doc)

    async def _save(self, ballot: Ballot) -> None:
        await self._kv.put(_VOTE_NS, ballot.vote_id, ballot.as_dict())


# -- task ownership -------------------------------------------------------------

class OwnershipRegistry:
    """Exactly one owner per task; claims, releases, and transfers."""

    def __init__(self, kv: KeyValueStore, *, known_specialists: Iterable[str] = ()
                 ) -> None:
        self._kv = kv
        self._scope = _SpecialistScope(known_specialists)

    async def claim(self, task_id: str, owner: str) -> bool:
        self._scope.require(owner)
        existing = await self._kv.get(_OWNERSHIP_NS, task_id)
        if existing is not None:
            return bool(existing["owner"] == owner)  # idempotent for same owner
        await self._kv.put(_OWNERSHIP_NS, task_id,
                           {"owner": owner, "at": datetime.now(UTC).isoformat()})
        return True

    async def owner_of(self, task_id: str) -> str | None:
        doc = await self._kv.get(_OWNERSHIP_NS, task_id)
        return doc["owner"] if doc else None

    async def release(self, task_id: str, owner: str) -> bool:
        doc = await self._kv.get(_OWNERSHIP_NS, task_id)
        if doc is None or doc["owner"] != owner:
            return False
        return await self._kv.delete(_OWNERSHIP_NS, task_id)

    async def transfer(self, task_id: str, from_owner: str, to_owner: str) -> bool:
        self._scope.require(to_owner)
        doc = await self._kv.get(_OWNERSHIP_NS, task_id)
        if doc is None or doc["owner"] != from_owner:
            return False
        await self._kv.put(_OWNERSHIP_NS, task_id,
                           {"owner": to_owner, "at": datetime.now(UTC).isoformat()})
        return True


# -- shared memory --------------------------------------------------------------

class SharedWorkspace:
    """A shared memory namespace collaborators read and write, over the tiered

    memory manager (so it inherits versioning and durable backends)."""

    def __init__(self, memory: MemoryManager, *, workspace: str) -> None:
        self._memory = memory
        self._workspace = workspace

    async def post(self, author: str, note: str) -> None:
        await self._memory.remember_fact(
            f"workspace:{self._workspace}", note, source=author)

    async def read(self, *, text: str = "") -> list[str]:
        records = await self._memory.project_memory(
            f"workspace:{self._workspace}", text=text)
        return [r.content for r in records]


# -- collaborative planning -----------------------------------------------------

@dataclass(slots=True)
class CollaborativePlan:
    """Several specialists contribute task specs into one merged plan."""

    goal: str
    _contributions: dict[str, list[TaskSpec]] = field(default_factory=dict)

    def contribute(self, specialist_id: str, specs: list[TaskSpec]) -> None:
        self._contributions.setdefault(specialist_id, []).extend(specs)

    def contributors(self) -> tuple[str, ...]:
        return tuple(sorted(self._contributions))

    async def build(self) -> AutonomousPlan:
        merged: list[TaskSpec] = []
        seen: set[str] = set()
        for specialist in sorted(self._contributions):
            for spec in self._contributions[specialist]:
                if spec.task_id in seen:
                    raise CollaborationError(
                        f"conflicting task id {spec.task_id!r} across contributors")
                seen.add(spec.task_id)
                merged.append(spec)
        if not merged:
            raise CollaborationError("no contributions to plan")
        return await GoalPlanner(StructuredDecomposer(merged)).plan(self.goal)
