"""The Engineering Organization — Prime's workforce blueprint.

Not a kernel subsystem: the organization is validated *data* (divisions →
departments → specialists) plus the binding layer that plugs it into
Prime's existing specialist registry. No OS or Prime contract is modified;
specialist *behavior* arrives in Phase 3 through the
:class:`ImplementationRegistry` seam.

Public contract: the model types, :class:`OrganizationRegistry` /
:func:`load_organization` (the validated single source of truth),
:func:`bind_to_prime` / :class:`ImplementationRegistry` (the Prime
integration), :func:`work_item_for` (spec-budgeted plan items), and
:func:`render_directory`. See ``docs/architecture/organization.md``.
"""

from jeevs.organization.binding import (
    ORG_EXECUTOR_PREFIX,
    ImplementationMissingError,
    ImplementationRegistry,
    SpecialistDispatcher,
    SpecialistRoutingError,
    bind_to_prime,
    resolve_specialist,
    work_item_for,
)
from jeevs.organization.directory import render_directory
from jeevs.organization.model import (
    ENGINEERING_TASK_CLASSES,
    FOUNDATIONS,
    PLANNED_PLUGINS,
    PLANNED_SKILLS,
    REFERENCE_GATES,
    STANDING_ORDERS,
    Department,
    Division,
    ReasoningBudget,
    SpecialistSpec,
)
from jeevs.organization.registry import (
    OrganizationIntegrityError,
    OrganizationRegistry,
    Placement,
    load_organization,
)

__all__ = [
    "ENGINEERING_TASK_CLASSES",
    "FOUNDATIONS",
    "ORG_EXECUTOR_PREFIX",
    "PLANNED_PLUGINS",
    "PLANNED_SKILLS",
    "REFERENCE_GATES",
    "STANDING_ORDERS",
    "Department",
    "Division",
    "ImplementationMissingError",
    "ImplementationRegistry",
    "OrganizationIntegrityError",
    "OrganizationRegistry",
    "Placement",
    "ReasoningBudget",
    "SpecialistDispatcher",
    "SpecialistRoutingError",
    "SpecialistSpec",
    "bind_to_prime",
    "load_organization",
    "render_directory",
    "resolve_specialist",
    "work_item_for",
]
