"""The autonomy layer — Jeevs as an autonomous engineering operating system.

Phase 5 composes the frozen Phase 1–4 contracts into autonomous behaviour;
it does not reimplement them. Everything here reuses the operating system's
existing abstractions:

- the event bus and persistence layer (durable event log, :mod:`.events`);
- the metrics registry (telemetry, tracing, timeline, :mod:`.telemetry`);
- the memory and run stores (tiered memory manager, :mod:`.memory`);
- routing profiles and pricing (goal planner, :mod:`.planner`);
- the workflow engine and Prime's orchestration discipline (autonomous
  executor with cancel/rollback/priority, :mod:`.orchestrator`);
- the plugin runtime (marketplace foundation, :mod:`.marketplace`);
- engineering intelligence and plugin health (learning layer,
  :mod:`.learning`).

No frozen package is modified; the autonomy layer plugs into public seams.
"""

from jeevs.autonomy.events import (
    AutonomyEvents,
    EventLog,
    StoredEvent,
    all_autonomy_events,
    autonomy_event,
    category_of,
)
from jeevs.autonomy.learning import (
    ExecutionOutcome,
    LearningEngine,
    Recommendation,
    Stat,
)
from jeevs.autonomy.marketplace import (
    DependencyResolver,
    LoadDecision,
    Marketplace,
    MarketplaceError,
    MarketplaceMetadata,
    PluginPackage,
    ResolutionResult,
    SemVer,
    compatible_with,
    discover_packages,
    generate_keypair,
    load_package,
    satisfies,
    sign_package,
    verify_package,
)
from jeevs.autonomy.memory import (
    MemoryManager,
    MemorySummary,
    MemoryUnavailable,
)
from jeevs.autonomy.orchestrator import (
    AutonomousOrchestrator,
    CancellationToken,
    ExecutionResult,
    ExecutionStatus,
    OrchestratorError,
    ResourceBudget,
    TaskContext,
    TaskOutcome,
    TaskRunner,
)
from jeevs.autonomy.planner import (
    AutonomousPlan,
    Decomposer,
    GoalPlanner,
    ModelDecomposer,
    PlanEstimate,
    PlannedTask,
    PlanValidationError,
    RetryStrategy,
    StructuredDecomposer,
    TaskSpec,
    default_retry,
    parallel_batches,
)
from jeevs.autonomy.runtime import AutonomyRuntime
from jeevs.autonomy.telemetry import (
    AutonomyMetrics,
    Span,
    TelemetryCollector,
    TimelineEntry,
    Tracer,
    log_context,
    structured_logger,
)
from jeevs.autonomy.workflows import (
    CompiledWorkflow,
    WorkflowBuilder,
    WorkflowDefinition,
    WorkflowError,
    WorkflowStep,
    compile_workflow,
    safe_eval,
)

__all__ = [
    "AutonomousOrchestrator",
    "AutonomousPlan",
    "AutonomyEvents",
    "AutonomyMetrics",
    "AutonomyRuntime",
    "CancellationToken",
    "CompiledWorkflow",
    "Decomposer",
    "DependencyResolver",
    "EventLog",
    "ExecutionOutcome",
    "ExecutionResult",
    "ExecutionStatus",
    "GoalPlanner",
    "LearningEngine",
    "LoadDecision",
    "Marketplace",
    "MarketplaceError",
    "MarketplaceMetadata",
    "OrchestratorError",
    "PluginPackage",
    "Recommendation",
    "ResolutionResult",
    "ResourceBudget",
    "SemVer",
    "Stat",
    "TaskContext",
    "TaskOutcome",
    "TaskRunner",
    "WorkflowBuilder",
    "WorkflowDefinition",
    "WorkflowError",
    "WorkflowStep",
    "compatible_with",
    "compile_workflow",
    "discover_packages",
    "generate_keypair",
    "load_package",
    "safe_eval",
    "satisfies",
    "sign_package",
    "verify_package",
    "MemoryManager",
    "MemorySummary",
    "MemoryUnavailable",
    "ModelDecomposer",
    "PlanEstimate",
    "PlanValidationError",
    "PlannedTask",
    "RetryStrategy",
    "Span",
    "StoredEvent",
    "StructuredDecomposer",
    "TaskSpec",
    "TelemetryCollector",
    "TimelineEntry",
    "Tracer",
    "all_autonomy_events",
    "autonomy_event",
    "category_of",
    "default_retry",
    "log_context",
    "parallel_batches",
    "structured_logger",
]
