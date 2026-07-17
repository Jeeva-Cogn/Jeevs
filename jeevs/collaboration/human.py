"""Human collaboration — approvals, reviews, comments, and notifications.

Where the multi-agent layer coordinates specialists, this layer brings
humans into the loop: approval requests that gate work, review threads with
comments, checkpoints, escalation when an approval stalls, delegation of
approval authority, and notifications. It composes the frozen escalation
discipline (an approver is never the requester) and Phase 4's audit and
session-checkpoint concepts, over the KV layer.

Notifications go to a pluggable :class:`NotificationSink`; a console/log sink
ships, and email/Slack are the same protocol behind a real client. The layer
never fabricates a delivery — a sink that cannot deliver says so.
"""

from __future__ import annotations

import dataclasses
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from jeevs.persistence import KeyValueStore

_APPROVAL_NS = "human-approval"
_THREAD_NS = "human-thread"


class ApprovalError(ValueError):
    pass


# -- notifications --------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Notification:
    channel: str
    recipient: str
    subject: str
    body: str
    delivered: bool
    detail: str = ""


class NotificationSink(Protocol):
    async def notify(self, recipient: str, subject: str,
                     body: str) -> Notification: ...


class RecordingNotificationSink:
    """A real in-process sink that records deliveries — used by the console

    channel and by tests. Delivery is truthful: it records what it received."""

    channel = "recording"

    def __init__(self) -> None:
        self.sent: list[Notification] = []

    async def notify(self, recipient: str, subject: str,
                     body: str) -> Notification:
        note = Notification(channel=self.channel, recipient=recipient,
                            subject=subject, body=body, delivered=True)
        self.sent.append(note)
        return note


class UnconfiguredNotificationSink:
    """The honest default when no channel is configured: it does not pretend

    to deliver."""

    channel = "unconfigured"

    async def notify(self, recipient: str, subject: str,
                     body: str) -> Notification:
        return Notification(channel=self.channel, recipient=recipient,
                            subject=subject, body=body, delivered=False,
                            detail="no notification channel configured")


# -- comment threads ------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Comment:
    author: str
    body: str
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


class ReviewThread:
    """A durable comment thread attached to a subject (a change, an approval)."""

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def comment(self, thread_id: str, author: str, body: str) -> Comment:
        doc = await self._kv.get(_THREAD_NS, thread_id) or {"comments": []}
        comment = Comment(author=author, body=body)
        doc["comments"].append({"author": comment.author, "body": comment.body,
                                "at": comment.at})
        await self._kv.put(_THREAD_NS, thread_id, doc)
        return comment

    async def comments(self, thread_id: str) -> list[Comment]:
        doc = await self._kv.get(_THREAD_NS, thread_id)
        return [Comment(**c) for c in doc["comments"]] if doc else []


# -- approvals ------------------------------------------------------------------

class ApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    approval_id: str
    requester: str
    approver: str
    subject: str
    detail: str
    state: str
    resolver: str = ""
    note: str = ""
    checkpoint: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ApprovalRequest:
        return cls(**d)


class ApprovalWorkflow:
    """Approvals with escalation, delegation, checkpoints, and notifications.

    The core rule mirrors the frozen escalation coordinator: **the requester
    can never approve their own request.**"""

    def __init__(self, kv: KeyValueStore, *,
                 notifications: NotificationSink | None = None) -> None:
        self._kv = kv
        self._notify = notifications or UnconfiguredNotificationSink()

    async def request(self, requester: str, approver: str, subject: str, *,
                      detail: str = "",
                      checkpoint: dict[str, Any] | None = None
                      ) -> ApprovalRequest:
        if requester == approver:
            raise ApprovalError("the requester cannot be the approver")
        approval = ApprovalRequest(
            approval_id=uuid.uuid4().hex[:16], requester=requester,
            approver=approver, subject=subject, detail=detail,
            state=ApprovalState.PENDING, checkpoint=checkpoint or {})
        await self._save(approval)
        await self._notify.notify(
            approver, f"Approval requested: {subject}",
            f"{requester} requests your approval. {detail}")
        return approval

    async def decide(self, approval_id: str, *, approved: bool, resolver: str,
                     note: str = "") -> ApprovalRequest:
        approval = await self._require(approval_id)
        if approval.state not in (ApprovalState.PENDING, ApprovalState.ESCALATED):
            raise ApprovalError(
                f"approval {approval_id!r} is already {approval.state}")
        if resolver == approval.requester:
            raise ApprovalError("the requester cannot resolve their own approval")
        state = ApprovalState.APPROVED if approved else ApprovalState.REJECTED
        updated = ApprovalRequest(**{**approval.as_dict(), "state": state,
                                     "resolver": resolver, "note": note})
        await self._save(updated)
        await self._notify.notify(
            approval.requester, f"Approval {state.value}: {approval.subject}",
            f"{resolver} {state.value} your request. {note}")
        return updated

    async def delegate(self, approval_id: str, *, to_approver: str,
                       by: str) -> ApprovalRequest:
        """Delegate approval authority to another approver."""
        approval = await self._require(approval_id)
        if to_approver == approval.requester:
            raise ApprovalError("cannot delegate approval to the requester")
        updated = ApprovalRequest(**{**approval.as_dict(),
                                     "approver": to_approver})
        await self._save(updated)
        await self._notify.notify(
            to_approver, f"Approval delegated: {approval.subject}",
            f"{by} delegated this approval to you.")
        return updated

    async def escalate(self, approval_id: str, *, to: str, reason: str
                       ) -> ApprovalRequest:
        approval = await self._require(approval_id)
        updated = ApprovalRequest(**{**approval.as_dict(),
                                     "state": ApprovalState.ESCALATED,
                                     "approver": to, "note": reason})
        await self._save(updated)
        await self._notify.notify(
            to, f"Approval escalated: {approval.subject}", reason)
        return updated

    async def pending_for(self, approver: str) -> list[ApprovalRequest]:
        return [a for a in await self._all()
                if a.approver == approver
                and a.state in (ApprovalState.PENDING, ApprovalState.ESCALATED)]

    async def get(self, approval_id: str) -> ApprovalRequest | None:
        doc = await self._kv.get(_APPROVAL_NS, approval_id)
        return ApprovalRequest.from_dict(doc) if doc else None

    async def _require(self, approval_id: str) -> ApprovalRequest:
        approval = await self.get(approval_id)
        if approval is None:
            raise ApprovalError(f"no approval {approval_id!r}")
        return approval

    async def _all(self) -> list[ApprovalRequest]:
        out = []
        for key in await self._kv.keys(_APPROVAL_NS):
            doc = await self._kv.get(_APPROVAL_NS, key)
            if doc:
                out.append(ApprovalRequest.from_dict(doc))
        return out

    async def _save(self, approval: ApprovalRequest) -> None:
        await self._kv.put(_APPROVAL_NS, approval.approval_id, approval.as_dict())


# A notify callable type, for callers that pass a function rather than a sink.
NotifyFn = Callable[[str, str, str], Awaitable[Notification]]
