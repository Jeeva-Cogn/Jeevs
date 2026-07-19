"""The mobile companion surface — the phone-sized slice of the platform.

:class:`CompanionFeed` is the backend a mobile client consumes. It is
backed entirely by real runtime components:

- **notifications** come from the real event bus: delivery phases, step
  failures, escalations, and report issuance are translated into
  prioritized feed items the moment the events fire. A :class:`PushChannel`
  (transport injected — APNs/FCM/webhook adapters plug in here) receives
  urgent items; :class:`RecordingPushChannel` is the honest in-process
  default that records instead of pretending to deliver.
- **approvals** read Prime's live escalation registry and resolve through
  ``Prime.resolve_escalation`` — the same operator surface, so all of its
  rules (no self-approval) apply.
- **project status / timeline** read the portfolio's recorded state.
- **chat / interrupt / resume** pass through the existing
  :class:`~jeevs.interface.session.PrimeSession` — the companion adds no
  second conversation path.

The mobile client itself is a design deliverable
(``docs/enhancements/mobile-companion.md``); this module is the entire
server-side contract it needs, and it is testable without any device.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from jeevs.delivery import ProjectPortfolio
from jeevs.events import Event, EventBus
from jeevs.prime import Escalation, Prime

# Bus events the feed translates, with their priorities.
_EVENT_PRIORITIES: dict[str, str] = {
    "prime.directive.received": "info",
    "prime.report.issued": "normal",
    "prime.directive.completed": "normal",
    "prime.directive.failed": "urgent",
    "prime.escalation.raised": "urgent",
    "workflow.step.failed": "normal",
    "delivery.completed": "normal",
    "delivery.failed": "urgent",
}


@dataclass(frozen=True, slots=True)
class FeedItem:
    """One notification in the companion feed."""

    kind: str                   # the originating event name
    priority: str               # "info" | "normal" | "urgent"
    title: str
    body: str
    correlation_id: str | None
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "priority": self.priority,
                "title": self.title, "body": self.body,
                "correlation_id": self.correlation_id, "at": self.at}


class PushChannel(Protocol):
    """Where urgent items go. Implementations wrap a real push transport;
    delivery status must be truthful."""

    async def push(self, item: FeedItem) -> bool: ...


class RecordingPushChannel:
    """The in-process default: records pushes, claims nothing more."""

    def __init__(self) -> None:
        self.pushed: list[FeedItem] = []

    async def push(self, item: FeedItem) -> bool:
        self.pushed.append(item)
        return True


class CompanionFeed:
    """The mobile client's server-side surface."""

    def __init__(
        self,
        *,
        prime: Prime | None = None,
        portfolio: ProjectPortfolio | None = None,
        push: PushChannel | None = None,
        feed_limit: int = 200,
    ) -> None:
        self._prime = prime
        self._portfolio = portfolio
        self._push = push
        self._limit = feed_limit
        self.items: list[FeedItem] = []
        self._detach: Callable[[], None] | None = None

    # -- the event-bus-backed feed --------------------------------------------

    def attach(self, bus: EventBus) -> None:
        if self._detach is not None:
            return
        self._detach = bus.subscribe("*", self._on_event)

    def detach(self) -> None:
        if self._detach is not None:
            self._detach()
            self._detach = None

    async def _on_event(self, event: Event) -> None:
        priority = _EVENT_PRIORITIES.get(event.name)
        if priority is None:
            return
        item = FeedItem(
            kind=event.name,
            priority=priority,
            title=event.name.replace(".", " "),
            body=self._summarize(event),
            correlation_id=event.correlation_id,
        )
        self.items.append(item)
        del self.items[: max(0, len(self.items) - self._limit)]
        if priority == "urgent" and self._push is not None:
            await self._push.push(item)

    @staticmethod
    def _summarize(event: Event) -> str:
        payload = event.payload
        for key in ("summary", "reason", "statement", "outcome"):
            if payload.get(key):
                return str(payload[key])
        return ", ".join(f"{k}={v}" for k, v in sorted(payload.items())[:4])

    def feed(self, *, priority: str | None = None) -> tuple[FeedItem, ...]:
        items = self.items
        if priority is not None:
            items = [i for i in items if i.priority == priority]
        return tuple(items)

    # -- approvals (Prime's real operator surface) ----------------------------

    def pending_approvals(self) -> tuple[dict[str, Any], ...]:
        if self._prime is None:
            return ()
        return tuple(
            {"escalation_id": e.escalation_id, "kind": e.kind.value,
             "summary": e.summary, "raised_at": e.raised_at.isoformat()}
            for e in self._prime.escalations.pending()
        )

    def approve(self, escalation_id: str, *, by: str,
                note: str = "") -> Escalation:
        if self._prime is None:
            raise RuntimeError("companion feed has no Prime attached")
        return self._prime.resolve_escalation(
            escalation_id, approved=True, resolver=by, note=note)

    def reject(self, escalation_id: str, *, by: str,
               note: str = "") -> Escalation:
        if self._prime is None:
            raise RuntimeError("companion feed has no Prime attached")
        return self._prime.resolve_escalation(
            escalation_id, approved=False, resolver=by, note=note)

    # -- project status -------------------------------------------------------

    def project_status(self) -> tuple[dict[str, Any], ...]:
        if self._portfolio is None:
            return ()
        return self._portfolio.overview()

    def snapshot(self) -> dict[str, Any]:
        """One phone-screen payload: feed head, approvals, project status."""
        return {
            "feed": [i.as_dict() for i in self.items[-20:]],
            "approvals": list(self.pending_approvals()),
            "projects": list(self.project_status()),
            "unread_urgent": sum(
                1 for i in self.items if i.priority == "urgent"
            ),
        }
