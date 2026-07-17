"""JeevsPlatform — the composition root of a running deployment.

One object builds and owns the whole stack: durable persistence behind the
frozen store protocols, Prime on the standard services, the plugin runtime
hosting the fifteen real bundles, all 35 specialists bound with governed
kits, intelligence collecting from the bus, the event bridge for
streaming, and the control-plane services (identity, secrets, settings,
projects, workspaces, sessions). The FastAPI app, the CLI, and the SDK's
local mode all drive *this* object — one composition, three surfaces.

Model backing is composed, never assumed: if a provider service is given
(or ``ANTHROPIC_API_KEY`` is present), specialists get real cognition;
otherwise every generation call fails with a message naming exactly what
to configure. A platform without credentials still boots, serves its
inventory, and reports honestly.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import uuid
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from jeevs.agents import CognitionError, CognitionProvider, CognitionRequest
from jeevs.config import JeevsConfig, load_config
from jeevs.intelligence import (
    AnalyticsEngine,
    IntelligenceCollector,
    ObservationStore,
    render_dashboard,
)
from jeevs.organization import REFERENCE_GATES, load_organization
from jeevs.persistence import PersistenceRegistry, default_registry
from jeevs.platform.assembly import (
    bind_governed_organization,
    register_bundles,
    standard_bundles,
)
from jeevs.platform.auth import ApiKeyService, AuditLog
from jeevs.platform.events import EventStreamBridge
from jeevs.platform.managers import ProjectManager, SessionManager, WorkspaceManager
from jeevs.platform.secrets import SecretsVault
from jeevs.platform.settings import SettingsService
from jeevs.platform.verification import ClaimLedgerVerifier, EvidenceRequiredCriterion
from jeevs.plugins import PluginRuntime
from jeevs.prime import EngineeringReport, Objective, Prime, PrimeServices
from jeevs.providers import AnthropicProvider, ModelCognitionProvider, ProviderService
from jeevs.quality import QualityGate
from jeevs.skills import load_library


class MissingCognition:
    """The honest placeholder when no model provider is composed."""

    async def generate(self, request: CognitionRequest) -> Any:
        raise CognitionError(
            "no model provider is composed — set ANTHROPIC_API_KEY (or "
            "construct JeevsPlatform with a cognition provider) to enable "
            "model-backed specialists"
        )


def default_provider_service(api_key: str) -> ProviderService:
    service = ProviderService()
    service.register(AnthropicProvider(api_key=api_key), prefixes=("claude-",))
    return service


@dataclasses.dataclass(slots=True)
class Submission:
    """One accepted objective and its (eventual) outcome."""

    submission_id: str
    objective: Objective
    session_id: str
    created_at: str
    task: asyncio.Task | None = None
    report: EngineeringReport | None = None
    error: str = ""


def _json_safe(value: Any) -> Any:
    def default(obj: Any) -> Any:
        if isinstance(obj, Enum):
            return obj.value
        return str(obj)
    return json.loads(json.dumps(value, default=default))


def report_as_dict(report: EngineeringReport) -> dict[str, Any]:
    return _json_safe(dataclasses.asdict(report))


def _escalation_dict(escalation: Any) -> dict[str, Any]:
    """JSON-safe projection of an :class:`Escalation`.

    Its public fields only — the dataclass carries a private ``asyncio.Event``
    (the resolution latch) that neither serializes nor deep-copies, so
    ``dataclasses.asdict`` cannot be used here."""
    return _json_safe({
        "escalation_id": escalation.escalation_id,
        "directive_id": escalation.directive_id,
        "kind": escalation.kind,
        "summary": escalation.summary,
        "detail": escalation.detail,
        "raised_at": escalation.raised_at,
        "resolved": escalation.resolved,
        "approved": escalation.approved,
        "resolver": escalation.resolver,
        "resolution_note": escalation.resolution_note,
    })


class JeevsPlatform:
    def __init__(
        self,
        *,
        config: JeevsConfig | None = None,
        state_dir: Path | None = None,
        backend: str = "sqlite",
        persistence: PersistenceRegistry | None = None,
        cognition: CognitionProvider | None = None,
        providers: ProviderService | None = None,
        workspace: Path | None = None,
        bundles: dict[str, object] | None = None,
    ) -> None:
        self.config = config or load_config()
        self.state_dir = Path(state_dir or self.config.kernel.state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)

        # Persistence: three stores from one named backend.
        registry = persistence or default_registry()
        chosen = registry.get(backend)
        self.backend_name = chosen.name
        self.kv = chosen.kv(self.state_dir)
        memory_store = chosen.memory(self.state_dir)
        run_store = chosen.runs(self.state_dir)

        # Model backing: explicit > environment > honest absence.
        self.providers = providers
        if self.providers is None:
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            if api_key:
                self.providers = default_provider_service(api_key)
        self.cognition: CognitionProvider = cognition or (
            ModelCognitionProvider(self.providers)
            if self.providers is not None else MissingCognition()
        )

        # The OS stack: Prime services with durable stores swapped in.
        self.org = load_organization()
        self.library = load_library()
        services = PrimeServices.standard(self.config)
        services.memory = memory_store
        services.runs = run_store
        services.verifiers.register(ClaimLedgerVerifier())
        for gate in REFERENCE_GATES:
            services.gates.register(
                QualityGate(gate, [EvidenceRequiredCriterion()])
            )
        self.services = services

        # Plugin runtime with the fifteen capability bundles, workspace-jailed.
        # Production composes the real local bundles; a deployment (or a test)
        # may inject its own bundle set through the same registration seam.
        self.workspace = Path(workspace or self.state_dir / "workspace")
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.runtime = PluginRuntime(self.org, services.hooks)
        register_bundles(self.runtime, bundles or standard_bundles(
            self.workspace, cognition=self.cognition,
        ))

        # Prime, with every specialist bound through governed kits.
        self.prime = Prime(services)
        self.implementations = bind_governed_organization(
            self.prime, self.org, self.library, self.runtime, self.cognition,
        )

        # Intelligence and streaming: observation-only attachments.
        self.observations = ObservationStore()
        self.collector = IntelligenceCollector(self.observations, self.org)
        self.events = EventStreamBridge()

        # Control-plane services.
        self.keys = ApiKeyService(self.kv)
        self.audit = AuditLog(self.kv)
        self.secrets = SecretsVault(self.kv, key_path=self.state_dir / "vault.key")
        self.settings = SettingsService(self.kv)
        self.projects = ProjectManager(self.kv)
        self.workspaces = WorkspaceManager(self.kv, self.state_dir / "workspaces")
        self.sessions = SessionManager(self.kv)

        self.submissions: dict[str, Submission] = {}
        self._started = False

    # -- lifecycle ---------------------------------------------------------------

    async def start(self) -> None:
        if self._started:
            return
        await self.prime.start()
        self.collector.attach(self.services.bus)
        self.events.attach(self.services.bus)
        self._started = True

    async def stop(self) -> None:
        if not self._started:
            return
        self.collector.detach()
        self.events.detach()
        await self.prime.stop()
        self._started = False

    @property
    def started(self) -> bool:
        return self._started

    # -- directives ------------------------------------------------------------------

    def submit(self, objective: Objective, *, session_id: str = "") -> Submission:
        """Accept an objective; Prime runs it as a background task."""
        if not self._started:
            raise RuntimeError("platform not started")
        submission = Submission(
            submission_id=uuid.uuid4().hex[:16],
            objective=objective,
            session_id=session_id,
            created_at=datetime.now(UTC).isoformat(),
        )
        submission.task = asyncio.get_running_loop().create_task(
            self._run(submission)
        )
        self.submissions[submission.submission_id] = submission
        return submission

    async def _run(self, submission: Submission) -> None:
        try:
            report = await self.prime.handle(submission.objective)
            submission.report = report
            self.collector.ingest_directive(self.prime, report.directive_id)
        except Exception as exc:  # noqa: BLE001 — surfaced in status, never lost
            submission.error = f"{type(exc).__name__}: {exc}"

    def submission_status(self, submission_id: str) -> dict[str, Any]:
        submission = self.submissions.get(submission_id)
        if submission is None:
            raise KeyError(f"no submission {submission_id!r}")
        status: dict[str, Any] = {
            "submission_id": submission_id,
            "session_id": submission.session_id,
            "created_at": submission.created_at,
            "statement": submission.objective.statement,
            "state": "running",
            "phase": None,
            "directive_id": None,
        }
        # The directive object holds the same objective instance — identity
        # is the race-free join key (Prime's API is frozen; it does not
        # return the directive id until the report).
        for directive in self.prime.directives.values():
            if directive.objective is submission.objective:
                status["phase"] = directive.phase.value
                status["directive_id"] = directive.directive_id
                break
        if submission.error:
            status["state"] = "failed"
            status["error"] = submission.error
        elif submission.report is not None:
            status["state"] = "concluded"
            status["outcome"] = submission.report.outcome.value
            status["directive_id"] = submission.report.directive_id
        return status

    def submission_report(self, submission_id: str) -> dict[str, Any] | None:
        submission = self.submissions.get(submission_id)
        if submission is None:
            raise KeyError(f"no submission {submission_id!r}")
        return None if submission.report is None else report_as_dict(submission.report)

    async def wait(self, submission_id: str) -> dict[str, Any]:
        submission = self.submissions[submission_id]
        if submission.task is not None:
            await submission.task
        return self.submission_status(submission_id)

    # -- escalations -----------------------------------------------------------------

    def pending_escalations(self) -> list[dict[str, Any]]:
        return [_escalation_dict(e) for e in self.prime.escalations.pending()]

    def resolve_escalation(self, escalation_id: str, *, approved: bool,
                           resolver: str, note: str = "") -> dict[str, Any]:
        escalation = self.prime.escalations.resolve(
            escalation_id, approved=approved, resolver=resolver, note=note,
        )
        return _escalation_dict(escalation)

    # -- intelligence ------------------------------------------------------------------

    def analytics(self) -> AnalyticsEngine:
        return AnalyticsEngine(self.observations, health=self.runtime.health,
                               library=self.library)

    def dashboard(self) -> str:
        return render_dashboard(self.observations, self.analytics())

    # -- recovery ---------------------------------------------------------------------

    async def recoverable_runs(self) -> list[str]:
        """Runs saved as active by a previous process — the crash-recovery

        inventory (the run store reconstructs any of them on load)."""
        return await self.services.runs.list_active()
