"""Multi-agent collaboration: delegation, review, consensus, ownership,

shared memory, collaborative planning — over real specialists only."""

import pytest

from jeevs.autonomy import MemoryManager, TaskSpec
from jeevs.collaboration import (
    CollaborationError,
    CollaborativePlan,
    ConsensusVote,
    DelegationRegistry,
    DelegationState,
    OwnershipRegistry,
    PeerReviewBoard,
    ReviewVerdict,
    SharedWorkspace,
    preference_rule,
)
from jeevs.collaboration.multiagent import ConflictRule
from jeevs.memory import InMemoryMemoryStore
from jeevs.persistence import InMemoryKeyValueStore
from jeevs.routing import TaskClass

SPECIALISTS = ("api-contract-architect", "fastapi-runtime-specialist",
               "data-model-architect", "code-reviewer")


# -- delegation -----------------------------------------------------------------

async def test_delegation_lifecycle() -> None:
    reg = DelegationRegistry(InMemoryKeyValueStore(),
                             known_specialists=SPECIALISTS)
    d = await reg.delegate("api-contract-architect",
                           "fastapi-runtime-specialist", "implement the routes")
    assert d.state == DelegationState.OFFERED
    accepted = await reg.respond(d.delegation_id, accept=True)
    assert accepted.state == DelegationState.ACCEPTED
    done = await reg.complete(d.delegation_id, "routes implemented")
    assert done.state == DelegationState.COMPLETED
    assert done.result == "routes implemented"


async def test_delegation_only_to_real_specialists() -> None:
    reg = DelegationRegistry(InMemoryKeyValueStore(),
                             known_specialists=SPECIALISTS)
    with pytest.raises(CollaborationError, match="unknown specialist"):
        await reg.delegate("api-contract-architect", "wizard", "magic")


async def test_cannot_delegate_to_self() -> None:
    reg = DelegationRegistry(InMemoryKeyValueStore(),
                             known_specialists=SPECIALISTS)
    with pytest.raises(CollaborationError, match="cannot delegate to itself"):
        await reg.delegate("api-contract-architect", "api-contract-architect", "x")


async def test_complete_requires_acceptance() -> None:
    reg = DelegationRegistry(InMemoryKeyValueStore(),
                             known_specialists=SPECIALISTS)
    d = await reg.delegate("api-contract-architect",
                           "fastapi-runtime-specialist", "task")
    with pytest.raises(CollaborationError, match="must be accepted"):
        await reg.complete(d.delegation_id, "result")


# -- peer review ----------------------------------------------------------------

async def test_peer_review_flow() -> None:
    board = PeerReviewBoard(InMemoryKeyValueStore(),
                            known_specialists=SPECIALISTS)
    review = await board.request("fastapi-runtime-specialist",
                                 "code-reviewer", "PR #42")
    assert review.verdict == ReviewVerdict.PENDING
    done = await board.submit(review.review_id, approved=True,
                              comments=("looks good",))
    assert done.verdict == ReviewVerdict.APPROVED
    assert done.comments == ("looks good",)


async def test_cannot_review_own_work() -> None:
    board = PeerReviewBoard(InMemoryKeyValueStore(),
                            known_specialists=SPECIALISTS)
    with pytest.raises(CollaborationError, match="cannot review its own"):
        await board.request("code-reviewer", "code-reviewer", "PR")


# -- consensus ------------------------------------------------------------------

async def test_consensus_reached_at_quorum() -> None:
    vote = ConsensusVote(InMemoryKeyValueStore(), known_specialists=SPECIALISTS)
    ballot = await vote.open("which database?", ("postgres", "mysql"), quorum=3)
    await vote.cast(ballot.vote_id, "api-contract-architect", "postgres")
    await vote.cast(ballot.vote_id, "data-model-architect", "postgres")
    # Below quorum: not reached.
    assert (await vote.tally(ballot.vote_id)).reached is False
    await vote.cast(ballot.vote_id, "fastapi-runtime-specialist", "mysql")
    result = await vote.tally(ballot.vote_id)
    assert result.reached is True
    assert result.decision == "postgres"
    assert result.tally == {"postgres": 2, "mysql": 1}


async def test_consensus_tie_resolved_deterministically() -> None:
    rule: ConflictRule = preference_rule(["mysql", "postgres"])
    vote = ConsensusVote(InMemoryKeyValueStore(),
                         known_specialists=SPECIALISTS, conflict_rule=rule)
    ballot = await vote.open("db?", ("postgres", "mysql"), quorum=2)
    await vote.cast(ballot.vote_id, "api-contract-architect", "postgres")
    await vote.cast(ballot.vote_id, "data-model-architect", "mysql")
    result = await vote.tally(ballot.vote_id)
    # Tie 1-1 → conflict rule prefers mysql.
    assert result.decision == "mysql"


async def test_one_vote_per_specialist() -> None:
    vote = ConsensusVote(InMemoryKeyValueStore(), known_specialists=SPECIALISTS)
    ballot = await vote.open("x", ("a", "b"), quorum=1)
    await vote.cast(ballot.vote_id, "api-contract-architect", "a")
    await vote.cast(ballot.vote_id, "api-contract-architect", "b")   # overwrites
    result = await vote.tally(ballot.vote_id)
    assert result.total_votes == 1
    assert result.decision == "b"


async def test_closed_vote_rejects_new_ballots() -> None:
    vote = ConsensusVote(InMemoryKeyValueStore(), known_specialists=SPECIALISTS)
    ballot = await vote.open("x", ("a", "b"), quorum=1)
    await vote.cast(ballot.vote_id, "api-contract-architect", "a")
    await vote.close(ballot.vote_id)
    with pytest.raises(CollaborationError, match="closed"):
        await vote.cast(ballot.vote_id, "data-model-architect", "b")


# -- ownership ------------------------------------------------------------------

async def test_task_ownership_is_exclusive() -> None:
    reg = OwnershipRegistry(InMemoryKeyValueStore(),
                            known_specialists=SPECIALISTS)
    assert await reg.claim("task-1", "api-contract-architect") is True
    # Another specialist cannot claim an owned task.
    assert await reg.claim("task-1", "data-model-architect") is False
    assert await reg.owner_of("task-1") == "api-contract-architect"


async def test_ownership_release_and_transfer() -> None:
    reg = OwnershipRegistry(InMemoryKeyValueStore(),
                            known_specialists=SPECIALISTS)
    await reg.claim("t", "api-contract-architect")
    assert await reg.transfer("t", "api-contract-architect",
                              "fastapi-runtime-specialist") is True
    assert await reg.owner_of("t") == "fastapi-runtime-specialist"
    assert await reg.release("t", "fastapi-runtime-specialist") is True
    assert await reg.owner_of("t") is None


# -- shared memory --------------------------------------------------------------

async def test_shared_workspace() -> None:
    manager = MemoryManager(InMemoryMemoryStore())
    ws = SharedWorkspace(manager, workspace="invoice-api")
    await ws.post("api-contract-architect", "contract uses cursor pagination")
    await ws.post("data-model-architect", "schema has a composite index")
    notes = await ws.read()
    assert len(notes) == 2
    focused = await ws.read(text="pagination")
    assert any("pagination" in n for n in focused)


# -- collaborative planning -----------------------------------------------------

async def test_collaborative_plan_merges_contributions() -> None:
    plan = CollaborativePlan(goal="ship the API")
    plan.contribute("api-contract-architect", [
        TaskSpec("contract", "design the contract", TaskClass.DEEP_REASONING)])
    plan.contribute("fastapi-runtime-specialist", [
        TaskSpec("implement", "implement routes", TaskClass.CODE_GENERATION,
                 depends_on=("contract",))])
    assert plan.contributors() == ("api-contract-architect",
                                   "fastapi-runtime-specialist")
    built = await plan.build()
    assert [t.task_id for t in built.tasks] == ["contract", "implement"]


async def test_collaborative_plan_rejects_conflicting_ids() -> None:
    plan = CollaborativePlan(goal="g")
    plan.contribute("a", [TaskSpec("dup", "x", TaskClass.CODE_GENERATION)])
    plan.contribute("b", [TaskSpec("dup", "y", TaskClass.CODE_GENERATION)])
    with pytest.raises(CollaborationError, match="conflicting task id"):
        await plan.build()
