"""Autonomous delivery — Prime as a complete software engineering lead.

This package turns a high-level product request ("build a modern Todo
application") into a delivered project by composing the existing runtime,
end to end:

- **Requirements** (:mod:`jeevs.delivery.requirements`): a product request
  becomes a PRD — requirements, acceptance criteria, constraints,
  assumptions, risks — through the same seam discipline as Prime's Advisor:
  a protocol with a deterministic floor and a model-backed implementation.
- **Architecture** (:mod:`jeevs.delivery.architecture`): an Architect
  produces the system design (modules, API contracts, database schema,
  folder structure, deployment plan) and Prime reviews it deterministically
  before any implementation starts.
- **Planning** (:mod:`jeevs.delivery.planning`): the reviewed design is
  compiled into a Prime :class:`~jeevs.prime.Objective` whose work items are
  addressed to the organization's real specialists via
  :func:`jeevs.organization.work_item_for` — Prime's planner, budgets,
  governance, verification, and gates all apply unchanged.
- **Execution**: :meth:`jeevs.prime.Prime.handle` runs the objective —
  delivery adds nothing to the directive pipeline.
- **Self-review** (:mod:`jeevs.delivery.review`): lint, tests, security,
  performance, documentation, and architecture reviews run against the real
  workspace; failures become fix objectives dispatched back through Prime
  until reviews pass or the round budget is exhausted — an honest failure,
  never a silent one.
- **Workspace** (:mod:`jeevs.delivery.workspace`): every project gets a
  durable workspace — source, artifacts, logs, timeline, context,
  checkpoints — and phase-level resume.
- **Deliverables** (:mod:`jeevs.delivery.deliverables`): README,
  architecture document, API documentation, deployment guide, test report,
  and release notes, assembled strictly from recorded state.
- **Direction** (:mod:`jeevs.delivery.director`): the lifecycle state
  machine that runs the above and signs off only on verified evidence.

Honesty contract (inherited from the OS): nothing here fabricates.
Requirements and architecture come from declared structure or a real model
through the cognition seam; reviews report only what actually executed;
the sign-off enumerates the evidence it stands on.
"""

from jeevs.delivery.architecture import (
    ApiEndpoint,
    Architect,
    ArchitectureDesign,
    ArchitectureError,
    ArchitectureOutcome,
    ArchitectureReview,
    ArchitectureReviewer,
    CognitiveArchitect,
    ConventionArchitect,
    EntitySpec,
    Lane,
    ModuleSpec,
    ReviewFinding,
    render_design_markdown,
)
from jeevs.delivery.background import (
    BackgroundDeliveryService,
    BackgroundJobError,
    JobOutcome,
)
from jeevs.delivery.deliverables import (
    DeliverableBundle,
    ReportDigest,
    assemble_deliverables,
)
from jeevs.delivery.director import (
    DeliveryDirector,
    DeliveryError,
    DeliveryOutcome,
    DeliveryReport,
    DeliverySignOff,
)
from jeevs.delivery.planning import DeliveryPlanner, DeliveryPlanningError, LaneRoster
from jeevs.delivery.portfolio import (
    DeliveryHistoryEntry,
    PortfolioError,
    ProjectPortfolio,
    ProjectRecord,
)
from jeevs.delivery.progress import (
    TERMINAL_DELIVERY_PHASES,
    DeliveryPhase,
    ProgressReporter,
    step_labels_for_lanes,
)
from jeevs.delivery.quality_report import (
    EngineeringQualityReport,
    QualityDimension,
    render_quality_markdown,
    score_delivery,
)
from jeevs.delivery.requirements import (
    CognitiveRequirementsAnalyst,
    ProductRequest,
    ProductRequirements,
    Requirement,
    RequirementsAnalyst,
    RequirementsError,
    RequirementsOutcome,
    RiskItem,
    StructuredRequirementsAnalyst,
)
from jeevs.delivery.review import (
    CommandReviewRunner,
    DocumentationPresenceRunner,
    PythonSyntaxLintRunner,
    ReviewBoard,
    ReviewKind,
    ReviewReport,
    ReviewResult,
    ReviewRunner,
    StaticSecurityScanRunner,
)
from jeevs.delivery.workspace import ProjectWorkspace, WorkspaceError

__all__ = [
    "TERMINAL_DELIVERY_PHASES",
    "ApiEndpoint",
    "Architect",
    "ArchitectureDesign",
    "ArchitectureError",
    "ArchitectureOutcome",
    "ArchitectureReview",
    "ArchitectureReviewer",
    "BackgroundDeliveryService",
    "BackgroundJobError",
    "CognitiveArchitect",
    "CognitiveRequirementsAnalyst",
    "CommandReviewRunner",
    "ConventionArchitect",
    "DeliverableBundle",
    "DeliveryDirector",
    "DeliveryError",
    "DeliveryHistoryEntry",
    "DeliveryOutcome",
    "DeliveryPhase",
    "DeliveryPlanner",
    "DeliveryPlanningError",
    "DeliveryReport",
    "DeliverySignOff",
    "DocumentationPresenceRunner",
    "EngineeringQualityReport",
    "EntitySpec",
    "JobOutcome",
    "Lane",
    "LaneRoster",
    "ModuleSpec",
    "PortfolioError",
    "ProductRequest",
    "ProductRequirements",
    "ProgressReporter",
    "ProjectPortfolio",
    "ProjectRecord",
    "ProjectWorkspace",
    "PythonSyntaxLintRunner",
    "QualityDimension",
    "ReportDigest",
    "Requirement",
    "RequirementsAnalyst",
    "RequirementsError",
    "RequirementsOutcome",
    "ReviewBoard",
    "ReviewFinding",
    "ReviewKind",
    "ReviewReport",
    "ReviewResult",
    "ReviewRunner",
    "RiskItem",
    "StaticSecurityScanRunner",
    "StructuredRequirementsAnalyst",
    "WorkspaceError",
    "assemble_deliverables",
    "render_design_markdown",
    "render_quality_markdown",
    "score_delivery",
    "step_labels_for_lanes",
]
