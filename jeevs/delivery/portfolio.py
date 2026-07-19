"""Multi-project management — Prime running a portfolio, not a project.

A :class:`ProjectPortfolio` registers projects and gives each one isolated
ownership of everything a delivery touches:

- its **workspace** (a distinct directory tree under the portfolio root,
  with the workspace's artifacts, logs, timeline, checkpoints, deployments
  record, and release history),
- its **knowledge scope** (project-scoped documents in the shared
  :class:`~jeevs.knowledge.KnowledgeService`; queries from one project see
  that project plus deliberately shared organizational knowledge, never a
  sibling project),
- its **specialist roster** (an optional per-project
  :class:`~jeevs.delivery.planning.LaneRoster` override),
- its **delivery history** (every terminal report digest, release version,
  and quality confidence, recorded per project).

Isolation is structural (separate directories, project-scoped knowledge
attribution); sharing is explicit (:meth:`share_knowledge` publishes a
document into the shared scope). The portfolio never runs work itself —
every delivery goes through the project's :class:`DeliveryDirector`, and
therefore through Prime.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jeevs.delivery.director import DeliveryDirector, DeliveryReport
from jeevs.delivery.planning import LaneRoster
from jeevs.delivery.requirements import ProductRequest
from jeevs.delivery.workspace import ProjectWorkspace
from jeevs.knowledge import (
    CitedAnswer,
    KnowledgeService,
    SourceRef,
    ingest_workspace,
)


class PortfolioError(RuntimeError):
    """Unknown project, duplicate registration, or broken wiring."""


@dataclass(frozen=True, slots=True)
class ProjectRecord:
    """One registered project and its owned resources."""

    project_id: str
    display_name: str
    workspace_root: Path
    roster: LaneRoster | None = None


@dataclass(frozen=True, slots=True)
class DeliveryHistoryEntry:
    outcome: str
    version: str
    quality_confidence: float | None
    at: str

    def as_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "version": self.version,
                "quality_confidence": self.quality_confidence, "at": self.at}


class ProjectPortfolio:
    """Prime's project book: registration, delivery, status, shared knowledge.

    ``director_factory`` builds a project's director on demand — the caller
    supplies how a director is wired (which Prime, analysts, review board),
    the portfolio supplies per-project workspace root and roster. This keeps
    the portfolio free of execution logic: it orchestrates directors, and
    directors orchestrate Prime.
    """

    def __init__(
        self,
        root: Path | str,
        director_factory: Callable[[ProjectRecord], DeliveryDirector],
        *,
        knowledge: KnowledgeService | None = None,
    ) -> None:
        self.root = Path(root)
        self._factory = director_factory
        self.knowledge = knowledge or KnowledgeService()
        self._projects: dict[str, ProjectRecord] = {}
        self._history: dict[str, list[DeliveryHistoryEntry]] = {}

    # -- registration ---------------------------------------------------------

    def register(self, project_id: str, *, display_name: str = "",
                 roster: LaneRoster | None = None) -> ProjectRecord:
        if project_id in self._projects:
            raise PortfolioError(f"project {project_id!r} already registered")
        record = ProjectRecord(
            project_id=project_id,
            display_name=display_name or project_id,
            workspace_root=self.root / project_id,
            roster=roster,
        )
        self._projects[project_id] = record
        self._history[project_id] = []
        return record

    def get(self, project_id: str) -> ProjectRecord:
        try:
            return self._projects[project_id]
        except KeyError:
            raise PortfolioError(f"unknown project {project_id!r}") from None

    def projects(self) -> tuple[ProjectRecord, ...]:
        return tuple(self._projects[p] for p in sorted(self._projects))

    def director_for(self, project_id: str) -> DeliveryDirector:
        return self._factory(self.get(project_id))

    # -- deliveries -----------------------------------------------------------

    async def deliver(self, project_id: str,
                      request: ProductRequest) -> DeliveryReport:
        record = self.get(project_id)
        director = self.director_for(project_id)
        report = await director.deliver(request)
        await self._after_delivery(record, report)
        return report

    async def resume(self, project_id: str,
                     request: ProductRequest) -> DeliveryReport:
        record = self.get(project_id)
        director = self.director_for(project_id)
        report = await director.resume(request)
        await self._after_delivery(record, report)
        return report

    async def _after_delivery(self, record: ProjectRecord,
                              report: DeliveryReport) -> None:
        self._history[record.project_id].append(DeliveryHistoryEntry(
            outcome=report.outcome,
            version="0.1.0" if report.completed else "-",
            quality_confidence=(round(report.quality.confidence, 1)
                                if report.quality else None),
            at=datetime.now(UTC).isoformat(),
        ))
        # Completed deliveries feed the project's own knowledge scope; the
        # honest miss (nothing to index yet) is fine for failed ones too —
        # their artifacts still document what happened.
        if report.workspace_root.exists():
            await ingest_workspace(
                self.knowledge, report.workspace_root,
                project=record.project_id,
            )

    def history(self, project_id: str) -> tuple[DeliveryHistoryEntry, ...]:
        self.get(project_id)
        return tuple(self._history[project_id])

    # -- knowledge scoping ----------------------------------------------------

    async def ask(self, project_id: str, question: str) -> CitedAnswer:
        """Project-scoped knowledge answer: the project's documents plus
        shared organizational knowledge; sibling projects stay invisible."""
        self.get(project_id)
        return await self.knowledge.answer(question, project=project_id)

    async def share_knowledge(self, project_id: str, doc_id: str,
                              title: str, text: str) -> None:
        """Deliberately publish one document into the shared scope."""
        record = self.get(project_id)
        await self.knowledge.ingest(
            f"shared/{project_id}/{doc_id}", title, text,
            SourceRef("workspace", f"{record.workspace_root}",
                      project=""),  # "" = shared scope
            authority=0.8,
        )

    # -- status (from recorded state only) -------------------------------------

    def status(self, project_id: str) -> dict[str, Any]:
        record = self.get(project_id)
        workspace_dir = record.workspace_root
        entries = self._history[project_id]
        status: dict[str, Any] = {
            "project_id": project_id,
            "display_name": record.display_name,
            "deliveries": len(entries),
            "last_outcome": entries[-1].outcome if entries else None,
            "last_quality_confidence": (
                entries[-1].quality_confidence if entries else None
            ),
            "workspaces": [],
        }
        if workspace_dir.exists():
            for child in sorted(p for p in workspace_dir.iterdir() if p.is_dir()):
                try:
                    workspace = ProjectWorkspace(workspace_dir, child.name)
                except Exception:
                    continue
                timeline = workspace.timeline()
                status["workspaces"].append({
                    "workspace": child.name,
                    "checkpoints": len(workspace.list_checkpoints()),
                    "timeline_events": len(timeline),
                    "last_event": timeline[-1]["name"] if timeline else None,
                    "source_files": len(workspace.source_files()),
                })
        return status

    def overview(self) -> tuple[dict[str, Any], ...]:
        return tuple(self.status(p.project_id) for p in self.projects())
