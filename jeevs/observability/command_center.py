"""The Prime Command Center — one view over real runtime state.

:class:`CommandCenter` aggregates whatever platform components it was
given — Prime, the project portfolio, the background delivery service, the
knowledge service, the tool registry, the delivery learning system, a
notification/companion feed — into one snapshot. Two rules:

- **Everything is read from the live component.** Directives come from
  ``prime.directives``, specialists from the specialist registry,
  escalations from the escalation coordinator, spend from the token
  ledger, jobs from the durable queue, knowledge stats from the index,
  tool health from the adapters' real counters.
- **Absent components are disclosed, not defaulted.** A command center
  wired without a background service reports ``"background": None`` — the
  dashboard never renders a zero that means "not connected" as a zero that
  means "idle".

The snapshot is JSON-safe (API/SDK-servable) and renders to a terminal
dashboard with :func:`render_command_center`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.delivery import BackgroundDeliveryService, ProjectPortfolio
from jeevs.intelligence import DeliveryLearning
from jeevs.knowledge import KnowledgeService
from jeevs.prime import Prime
from jeevs.tools import ToolRegistry


@dataclass(frozen=True, slots=True)
class CommandCenterSnapshot:
    """One moment of the platform, from real state only."""

    at: str
    sections: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"at": self.at, **self.sections}


class CommandCenter:
    """Aggregates injected live components; never invents a panel."""

    def __init__(
        self,
        *,
        prime: Prime | None = None,
        portfolio: ProjectPortfolio | None = None,
        background: BackgroundDeliveryService | None = None,
        knowledge: KnowledgeService | None = None,
        tools: ToolRegistry | None = None,
        learning: DeliveryLearning | None = None,
    ) -> None:
        self._prime = prime
        self._portfolio = portfolio
        self._background = background
        self._knowledge = knowledge
        self._tools = tools
        self._learning = learning

    async def snapshot(self) -> CommandCenterSnapshot:
        sections: dict[str, Any] = {}

        sections["prime"] = self._prime_section() if self._prime else None
        sections["projects"] = (
            list(self._portfolio.overview()) if self._portfolio else None
        )
        if self._background is not None:
            jobs = await self._background.jobs()
            sections["background"] = {
                "queue": jobs[0]["stats"] if jobs else {},
                "pending_jobs": [j for j in jobs[1:]],
            }
        else:
            sections["background"] = None
        if self._knowledge is not None:
            sections["knowledge"] = {
                "stats": await self._knowledge.stats(),
                "freshness": {
                    **self._knowledge.freshness(),
                },
            }
        else:
            sections["knowledge"] = None
        sections["tools"] = (
            {"health": list(self._tools.health_report()),
             "capabilities": {
                 c: list(names)
                 for c, names in self._tools.capability_matrix().items()
             }}
            if self._tools else None
        )
        sections["learning"] = (
            self._learning.summary() if self._learning else None
        )
        return CommandCenterSnapshot(
            at=datetime.now(UTC).isoformat(), sections=sections,
        )

    def _prime_section(self) -> dict[str, Any]:
        assert self._prime is not None
        directives = list(self._prime.directives.values())
        active = [d for d in directives if not d.is_terminal]
        pending = self._prime.escalations.pending()
        # Read-only peek at the injected service bundle: the ledger is the
        # single source of spend truth and exposes it publicly.
        spend_by_model = self._prime._services.ledger.spend_by_model()
        return {
            "health": self._prime.health().status.value,
            "directives_total": len(directives),
            "directives_active": [
                {"directive_id": d.directive_id, "phase": d.phase.value,
                 "statement": d.objective.statement}
                for d in active
            ],
            "specialists_active": self._prime.specialists.active_names(),
            "approvals_pending": [
                {"escalation_id": e.escalation_id, "kind": e.kind.value,
                 "summary": e.summary}
                for e in pending
            ],
            "tokens_spent": sum(spend_by_model.values()),
            "tokens_by_model": dict(sorted(spend_by_model.items())),
        }


def render_command_center(snapshot: CommandCenterSnapshot) -> str:
    """Terminal rendering; disconnected panels say so explicitly."""
    data = snapshot.as_dict()
    lines = [f"# Prime Command Center — {data['at']}", ""]

    def panel(name: str, body: list[str]) -> None:
        lines.append(f"## {name}")
        lines.extend(body or ["(empty)"])
        lines.append("")

    prime = data.get("prime")
    if prime is None:
        panel("Prime", ["not connected"])
    else:
        body = [f"health: {prime['health']}",
                f"directives: {prime['directives_total']} total, "
                f"{len(prime['directives_active'])} active",
                "active specialists: "
                + (", ".join(prime["specialists_active"]) or "none")]
        body.extend(
            f"APPROVAL NEEDED [{a['kind']}] {a['summary']}"
            for a in prime["approvals_pending"]
        )
        body.append(f"tokens spent: {prime['tokens_spent']}")
        panel("Prime", body)

    projects = data.get("projects")
    if projects is None:
        panel("Projects", ["not connected"])
    else:
        panel("Projects", [
            f"{p['project_id']}: {p['deliveries']} delivery(ies), "
            f"last={p['last_outcome'] or '-'}, "
            f"confidence={p['last_quality_confidence'] or '-'}"
            for p in projects
        ] or ["no projects registered"])

    background = data.get("background")
    if background is None:
        panel("Background jobs", ["not connected"])
    else:
        stats = background.get("queue", {})
        panel("Background jobs", [
            ", ".join(f"{k}={v}" for k, v in sorted(stats.items())) or "idle",
        ] + [
            f"queued: {j.get('task_id')} ({j.get('payload', {}).get('project_id')})"
            for j in background.get("pending_jobs", [])
        ])

    knowledge = data.get("knowledge")
    if knowledge is None:
        panel("Knowledge", ["not connected"])
    else:
        stats = knowledge["stats"]
        fresh = knowledge["freshness"]
        panel("Knowledge", [
            f"documents: {stats.get('documents', 0)}, "
            f"chunks: {stats.get('chunks', 0)}",
            f"stale: {len(fresh.get('stale', []))}",
        ])

    tools = data.get("tools")
    if tools is None:
        panel("Tools", ["not connected"])
    else:
        panel("Tools", [
            f"{h['tool']}: {'configured' if h['configured'] else 'UNCONFIGURED'}"
            f" calls={h['calls']} failures={h['failures']} "
            f"avg={h['avg_latency_ms']}ms"
            for h in tools["health"]
        ] or ["no tools registered"])

    learning = data.get("learning")
    if learning is None:
        panel("Learning", ["not connected"])
    else:
        panel("Learning", [
            f"deliveries observed: {learning['deliveries']} "
            f"(completed {learning['completed']}, failed {learning['failed']})",
            f"mean quality confidence: "
            f"{learning['mean_quality_confidence'] or 'no data'}",
        ])

    return "\n".join(lines)
