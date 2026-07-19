"""Prime — the Executive Engineering Director of Jeevs Software.

The only interface between the operator and the engineering organization.
Prime plans, delegates, verifies, decides, coordinates, and reports; it is
structurally barred (governance policy + fail-closed hook) from implementing
anything itself. Specialist ``StepExecutor``s do all engineering work.

Public contract: :class:`Prime`, :class:`PrimeServices`, the objective model
(:class:`Objective`, :class:`WorkItem`), the directive lifecycle
(:class:`Directive`, :class:`DirectivePhase`), the advisor seam
(:class:`Advisor`, :class:`StructuredAdvisor`), escalations, and the
engineering report. See ``docs/subsystems/prime.md`` for the full design.
"""

from jeevs.prime.advisor import Advisor, AdvisorError, StructuredAdvisor
from jeevs.prime.conduct import PROHIBITED_ACTION_PREFIXES, PrimeConductPolicy
from jeevs.prime.decision import (
    DecisionEngine,
    DecisionOption,
    DecisionSignals,
    DecisionType,
    LadderCriterion,
    PrimeDecision,
)
from jeevs.prime.escalation import (
    Escalation,
    EscalationCoordinator,
    EscalationKind,
    SelfResolutionError,
    UnknownEscalationError,
)
from jeevs.prime.intent import (
    ComplexityTier,
    IntentAssessment,
    IntentKind,
    Objective,
    WorkItem,
)
from jeevs.prime.orchestration import (
    OrchestrationError,
    SpecialistLifecycle,
    SpecialistRegistry,
    SpecialistUnavailableError,
)
from jeevs.prime.planning import ExecutionPlan, PlanEstimate, PlanningError, StepEstimate
from jeevs.prime.reporting import (
    DirectiveOutcome,
    EngineeringReport,
    render_markdown,
)
from jeevs.prime.runtime import (
    Prime,
    PrimeBusyError,
    PrimeNotStartedError,
    PrimeServices,
)
from jeevs.prime.state import (
    TERMINAL_PHASES,
    Directive,
    DirectivePhase,
    InvalidTransitionError,
)

__all__ = [
    "PROHIBITED_ACTION_PREFIXES",
    "TERMINAL_PHASES",
    "Advisor",
    "AdvisorError",
    "ComplexityTier",
    "DecisionEngine",
    "DecisionOption",
    "DecisionSignals",
    "DecisionType",
    "Directive",
    "DirectiveOutcome",
    "DirectivePhase",
    "EngineeringReport",
    "Escalation",
    "EscalationCoordinator",
    "EscalationKind",
    "ExecutionPlan",
    "IntentAssessment",
    "IntentKind",
    "InvalidTransitionError",
    "LadderCriterion",
    "Objective",
    "OrchestrationError",
    "PlanEstimate",
    "PlanningError",
    "Prime",
    "PrimeBusyError",
    "PrimeConductPolicy",
    "PrimeDecision",
    "PrimeNotStartedError",
    "PrimeServices",
    "SelfResolutionError",
    "SpecialistLifecycle",
    "SpecialistRegistry",
    "SpecialistUnavailableError",
    "StepEstimate",
    "StructuredAdvisor",
    "UnknownEscalationError",
    "WorkItem",
    "render_markdown",
]
