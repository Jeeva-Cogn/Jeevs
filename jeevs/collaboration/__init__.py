"""Collaboration — between specialists (multi-agent) and with humans.

Two layers that coordinate work without ever adding or duplicating a
specialist (the frozen organization owns those):

- :mod:`.multiagent` — delegation, peer review, voting/consensus with
  deterministic conflict resolution, exclusive task ownership, shared memory,
  and collaborative planning. Every named agent is validated against the set
  of real specialists.
- :mod:`.human` — approval workflows with escalation, delegation, checkpoints,
  comment threads, and pluggable notifications. The requester can never
  approve their own request, mirroring the frozen escalation discipline.
"""

from jeevs.collaboration.human import (
    ApprovalError,
    ApprovalRequest,
    ApprovalState,
    ApprovalWorkflow,
    Comment,
    Notification,
    NotificationSink,
    RecordingNotificationSink,
    ReviewThread,
    UnconfiguredNotificationSink,
)
from jeevs.collaboration.multiagent import (
    Ballot,
    CollaborationError,
    CollaborativePlan,
    ConsensusResult,
    ConsensusVote,
    Delegation,
    DelegationRegistry,
    DelegationState,
    OwnershipRegistry,
    PeerReviewBoard,
    Review,
    ReviewVerdict,
    SharedWorkspace,
    preference_rule,
)

__all__ = [
    "ApprovalError",
    "ApprovalRequest",
    "ApprovalState",
    "ApprovalWorkflow",
    "Ballot",
    "CollaborationError",
    "CollaborativePlan",
    "Comment",
    "ConsensusResult",
    "ConsensusVote",
    "Delegation",
    "DelegationRegistry",
    "DelegationState",
    "Notification",
    "NotificationSink",
    "OwnershipRegistry",
    "PeerReviewBoard",
    "RecordingNotificationSink",
    "Review",
    "ReviewThread",
    "ReviewVerdict",
    "SharedWorkspace",
    "UnconfiguredNotificationSink",
    "preference_rule",
]
