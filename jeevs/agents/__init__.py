"""Specialist implementations — the engineering organization's behavior.

Phase 3B: every specialist defined by the organization becomes a production
``StepExecutor``, built from one shared lifecycle
(:class:`SpecialistExecutor`) plus a per-specialist :class:`Procedure`.
Everything arrives by constructor injection — the spec, the skill
composition, the capability kit (plugin interfaces only; no direct system
access), and the cognition provider. Registration flows through the
organization's existing ``ImplementationRegistry``; no runtime contract
changed.

Public contract: the capability interfaces and :class:`CapabilityKit`, the
cognition seam, the executor base and its validation errors, the
:data:`PROCEDURES` catalog, and :func:`build_implementations`.
See ``docs/architecture/specialist-implementations.md``.
"""

from jeevs.agents.base import (
    METHOD_SECTIONS,
    REASONING_ALLOWANCE,
    BudgetViolation,
    EvidenceRecord,
    EvidenceViolation,
    Procedure,
    SpecialistConstructionError,
    SpecialistExecutor,
    WorkContext,
    WorkOrderError,
)
from jeevs.agents.capabilities import (
    CAPABILITY_INTERFACES,
    CapabilityError,
    CapabilityKit,
    ToolRun,
)
from jeevs.agents.cognition import (
    CognitionError,
    CognitionProvider,
    CognitionRequest,
    CognitionResponse,
)
from jeevs.agents.factory import AssemblyError, build_implementations, validate_assembly
from jeevs.agents.procedures import PROCEDURES
from jeevs.agents.procedures.common import ProcedureFailure

__all__ = [
    "CAPABILITY_INTERFACES",
    "METHOD_SECTIONS",
    "PROCEDURES",
    "REASONING_ALLOWANCE",
    "AssemblyError",
    "BudgetViolation",
    "CapabilityError",
    "CapabilityKit",
    "CognitionError",
    "CognitionProvider",
    "CognitionRequest",
    "CognitionResponse",
    "EvidenceRecord",
    "EvidenceViolation",
    "Procedure",
    "ProcedureFailure",
    "SpecialistConstructionError",
    "SpecialistExecutor",
    "ToolRun",
    "WorkContext",
    "WorkOrderError",
    "build_implementations",
    "validate_assembly",
]
