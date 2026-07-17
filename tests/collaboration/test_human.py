"""Human collaboration: approvals, escalation, delegation, comments, notify."""

import pytest

from jeevs.collaboration import (
    ApprovalError,
    ApprovalState,
    ApprovalWorkflow,
    RecordingNotificationSink,
    ReviewThread,
    UnconfiguredNotificationSink,
)
from jeevs.persistence import InMemoryKeyValueStore

# -- approvals ------------------------------------------------------------------

async def test_approval_flow_and_notifications() -> None:
    sink = RecordingNotificationSink()
    wf = ApprovalWorkflow(InMemoryKeyValueStore(), notifications=sink)
    approval = await wf.request("alice", "bob", "deploy to prod",
                                detail="release 1.2")
    assert approval.state == ApprovalState.PENDING
    # bob was notified.
    assert sink.sent[0].recipient == "bob"
    decided = await wf.decide(approval.approval_id, approved=True, resolver="bob",
                              note="ship it")
    assert decided.state == ApprovalState.APPROVED
    # alice was notified of the outcome.
    assert any(n.recipient == "alice" for n in sink.sent)


async def test_requester_cannot_approve_own_request() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    approval = await wf.request("alice", "bob", "x")
    with pytest.raises(ApprovalError, match="cannot resolve their own"):
        await wf.decide(approval.approval_id, approved=True, resolver="alice")


async def test_requester_cannot_be_approver() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    with pytest.raises(ApprovalError, match="cannot be the approver"):
        await wf.request("alice", "alice", "x")


async def test_double_decision_rejected() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    approval = await wf.request("alice", "bob", "x")
    await wf.decide(approval.approval_id, approved=True, resolver="bob")
    with pytest.raises(ApprovalError, match="already"):
        await wf.decide(approval.approval_id, approved=False, resolver="bob")


async def test_checkpoint_carried_on_approval() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    approval = await wf.request("alice", "bob", "resume run",
                                checkpoint={"run_id": "r-1", "step": 3})
    assert approval.checkpoint == {"run_id": "r-1", "step": 3}


# -- delegation & escalation ----------------------------------------------------

async def test_delegate_approval_authority() -> None:
    sink = RecordingNotificationSink()
    wf = ApprovalWorkflow(InMemoryKeyValueStore(), notifications=sink)
    approval = await wf.request("alice", "bob", "x")
    delegated = await wf.delegate(approval.approval_id, to_approver="carol",
                                  by="bob")
    assert delegated.approver == "carol"
    # carol can now decide.
    decided = await wf.decide(approval.approval_id, approved=True,
                              resolver="carol")
    assert decided.state == ApprovalState.APPROVED


async def test_cannot_delegate_to_requester() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    approval = await wf.request("alice", "bob", "x")
    with pytest.raises(ApprovalError, match="delegate approval to the requester"):
        await wf.delegate(approval.approval_id, to_approver="alice", by="bob")


async def test_escalation() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    approval = await wf.request("alice", "bob", "x")
    escalated = await wf.escalate(approval.approval_id, to="director",
                                  reason="bob unavailable")
    assert escalated.state == ApprovalState.ESCALATED
    assert escalated.approver == "director"
    # The director can resolve an escalated request.
    decided = await wf.decide(approval.approval_id, approved=True,
                              resolver="director")
    assert decided.state == ApprovalState.APPROVED


async def test_pending_for_approver() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore())
    await wf.request("alice", "bob", "one")
    await wf.request("alice", "bob", "two")
    await wf.request("alice", "carol", "three")
    assert len(await wf.pending_for("bob")) == 2
    assert len(await wf.pending_for("carol")) == 1


# -- comment threads ------------------------------------------------------------

async def test_review_thread_comments() -> None:
    thread = ReviewThread(InMemoryKeyValueStore())
    await thread.comment("t-1", "alice", "please add tests")
    await thread.comment("t-1", "bob", "done")
    comments = await thread.comments("t-1")
    assert [c.author for c in comments] == ["alice", "bob"]
    assert comments[0].body == "please add tests"


# -- notifications --------------------------------------------------------------

async def test_unconfigured_sink_does_not_pretend_to_deliver() -> None:
    wf = ApprovalWorkflow(InMemoryKeyValueStore(),
                          notifications=UnconfiguredNotificationSink())
    approval = await wf.request("alice", "bob", "x")
    # The workflow still works; the notification is honestly marked undelivered.
    note = await UnconfiguredNotificationSink().notify("bob", "s", "b")
    assert note.delivered is False
    assert "no notification channel" in note.detail
    assert approval.state == ApprovalState.PENDING
