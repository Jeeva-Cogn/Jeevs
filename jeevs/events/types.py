"""Event types and the canonical event-name catalog.

Every observable state change in the OS is announced as an :class:`Event` on
the event bus. Event names are dot-delimited, lowercase, and namespaced by the
emitting subsystem (``workflow.step.completed``). Subscribers may match exact
names or a trailing wildcard segment (``workflow.*``).

Events are immutable facts about the past. Emitting an event never blocks the
emitter on subscriber work, and subscribers can never veto the action that
produced the event — vetoing is what hooks (``jeevs.hooks``) are for.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class EventCategory(StrEnum):
    """Coarse grouping used for filtering, retention, and metrics rollups."""

    LIFECYCLE = "lifecycle"      # kernel boot/shutdown, subsystem health
    WORKFLOW = "workflow"        # workflow and step state transitions
    GOVERNANCE = "governance"    # policy decisions, escalations
    RESOURCE = "resource"        # token spend, budget thresholds
    KNOWLEDGE = "knowledge"      # memory writes, knowledge index updates
    QUALITY = "quality"          # gate results, verification outcomes
    EXTENSION = "extension"      # plugin/skill load, unload, failure
    DIRECTIVE = "directive"      # Prime: objective intake through final report


@dataclass(frozen=True, slots=True)
class Event:
    """An immutable record of something that happened inside the OS.

    ``payload`` must be JSON-serializable: events are persisted to the event
    log and replayed for audit, so they cannot carry live object references.
    ``correlation_id`` ties every event caused by one user request together;
    the kernel assigns it at request ingress and subsystems must propagate it.
    """

    name: str
    category: EventCategory
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "kernel"
    correlation_id: str | None = None
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class CoreEvents:
    """Canonical names for events emitted by the kernel and subsystems.

    Plugins and future agents must reuse these constants rather than
    re-declaring strings, so that the catalog stays greppable and typo-safe.
    """

    # Kernel lifecycle
    KERNEL_BOOT_STARTED = "kernel.boot.started"
    KERNEL_BOOT_COMPLETED = "kernel.boot.completed"
    KERNEL_SHUTDOWN_STARTED = "kernel.shutdown.started"
    SUBSYSTEM_STARTED = "kernel.subsystem.started"
    SUBSYSTEM_FAILED = "kernel.subsystem.failed"

    # Workflow engine
    WORKFLOW_STARTED = "workflow.run.started"
    WORKFLOW_COMPLETED = "workflow.run.completed"
    WORKFLOW_FAILED = "workflow.run.failed"
    STEP_STARTED = "workflow.step.started"
    STEP_COMPLETED = "workflow.step.completed"
    STEP_FAILED = "workflow.step.failed"

    # Governance
    POLICY_DENIED = "governance.policy.denied"
    POLICY_ESCALATED = "governance.policy.escalated"

    # Token engine
    BUDGET_THRESHOLD = "tokens.budget.threshold"
    BUDGET_EXHAUSTED = "tokens.budget.exhausted"
    COMPACTION_TRIGGERED = "tokens.compaction.triggered"

    # Memory / knowledge
    MEMORY_WRITTEN = "memory.record.written"
    KNOWLEDGE_INDEXED = "knowledge.document.indexed"

    # Verification / quality
    VERIFICATION_PASSED = "verification.check.passed"
    VERIFICATION_FAILED = "verification.check.failed"
    GATE_PASSED = "quality.gate.passed"
    GATE_FAILED = "quality.gate.failed"

    # Extensions
    PLUGIN_LOADED = "extension.plugin.loaded"
    PLUGIN_FAILED = "extension.plugin.failed"
    SKILL_LOADED = "extension.skill.loaded"

    # Model routing
    MODEL_SELECTED = "routing.model.selected"
    MODEL_FALLBACK = "routing.model.fallback"

    # Prime (Executive Engineering Director)
    DIRECTIVE_RECEIVED = "prime.directive.received"
    DIRECTIVE_PHASE_CHANGED = "prime.directive.phase_changed"
    DIRECTIVE_COMPLETED = "prime.directive.completed"
    DIRECTIVE_FAILED = "prime.directive.failed"
    PLAN_CREATED = "prime.plan.created"
    ESCALATION_RAISED = "prime.escalation.raised"
    ESCALATION_RESOLVED = "prime.escalation.resolved"
    SPECIALIST_ACTIVATED = "prime.specialist.activated"
    SPECIALIST_DEACTIVATED = "prime.specialist.deactivated"
    REPORT_ISSUED = "prime.report.issued"
