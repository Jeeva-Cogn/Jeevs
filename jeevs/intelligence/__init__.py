"""Engineering Intelligence — observes, measures, optimizes, advises.

Never controls: the intelligence layer reads public seams (the event bus,
concluded directives, plugin health, the skill library) and produces
observations, analytics, dashboards, and *approval-gated* improvement
proposals. Prime remains the only orchestrator; nothing here holds a
control surface, and nothing updates knowledge or skills automatically.

Public contract: the observation records, :class:`IntelligenceCollector`,
:class:`AnalyticsEngine`, :func:`render_dashboard`, and the
:class:`ImprovementPipeline`.
See ``docs/architecture/intelligence-and-plugins.md``.
"""

from jeevs.intelligence.analytics import AnalyticsEngine
from jeevs.intelligence.collector import IntelligenceCollector
from jeevs.intelligence.delivery_insights import (
    DeliveryLearning,
    DeliveryObservation,
    ImprovementReport,
)
from jeevs.intelligence.improvement import (
    ImprovementCase,
    ImprovementPipeline,
    ImprovementState,
    ImprovementStateError,
    Lesson,
    SelfApprovalError,
    UpdateProposal,
    next_version,
)
from jeevs.intelligence.records import (
    RECORD_VERSION,
    BudgetKind,
    BudgetReading,
    DirectiveObservation,
    ObservationStore,
    StepObservation,
)
from jeevs.intelligence.reports import render_dashboard

__all__ = [
    "RECORD_VERSION",
    "AnalyticsEngine",
    "BudgetKind",
    "BudgetReading",
    "DeliveryLearning",
    "DeliveryObservation",
    "DirectiveObservation",
    "ImprovementCase",
    "ImprovementPipeline",
    "ImprovementReport",
    "ImprovementState",
    "ImprovementStateError",
    "IntelligenceCollector",
    "Lesson",
    "ObservationStore",
    "SelfApprovalError",
    "StepObservation",
    "UpdateProposal",
    "next_version",
    "render_dashboard",
]
