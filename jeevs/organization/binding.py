"""StepExecutor integration — how the organization plugs into Prime.

Prime's ``SpecialistRegistry`` routes by task class; the organization has
many specialists per class. The bridge, using only Prime's public API:

- :func:`bind_to_prime` registers **one dispatcher per engineering task
  class** with Prime. Prime's existing activation lifecycle applies
  unchanged: dispatchers are dormant until a plan needs their class, and
  only Prime activates them.
- Each :class:`SpecialistDispatcher` resolves the exact specialist for a
  step deterministically — an explicit ``[specialist:<id>]`` tag in the step
  description wins; otherwise the step must match exactly one specialist's
  activation triggers. Zero or multiple matches raise
  :class:`SpecialistRoutingError`: routing never guesses.
- Specialist *implementations* (Phase 3) register with the
  :class:`ImplementationRegistry`. A dispatcher instantiates an
  implementation only when a step actually routes to it — second-level
  dormancy — and a specialist without an implementation fails the step
  honestly, naming the gap.

Token/context policy at the seam: :func:`work_item_for` builds Prime
``WorkItem``s whose budgets come from the specialist's spec, so plans carry
each specialist's declared context and token ceilings without any change to
Prime's planner.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from jeevs.governance import RiskLevel
from jeevs.organization.model import SpecialistSpec
from jeevs.organization.registry import OrganizationRegistry
from jeevs.prime import Prime, WorkItem
from jeevs.routing import TaskClass
from jeevs.workflow import StepExecutor, StepState, WorkflowRun

SPECIALIST_TAG = re.compile(r"^\s*\[specialist:([a-z][a-z0-9-]+)\]\s*")

# Registered under this owner prefix in Prime's registry so org executors
# are recognizable in reports and events.
ORG_EXECUTOR_PREFIX = "organization"

ImplementationFactory = Callable[[SpecialistSpec], StepExecutor]


class SpecialistRoutingError(RuntimeError):
    """A step could not be routed to exactly one specialist."""


class ImplementationMissingError(RuntimeError):
    """The routed specialist exists in the blueprint but has no Phase 3

    implementation registered."""


class ImplementationRegistry:
    """Phase 3 seam: specialist id → executor factory.

    The blueprint ships with this empty; tests and Phase 3 populate it."""

    def __init__(self) -> None:
        self._factories: dict[str, ImplementationFactory] = {}

    def register(self, specialist_id: str, factory: ImplementationFactory) -> None:
        if specialist_id in self._factories:
            raise ValueError(f"implementation for {specialist_id!r} already registered")
        self._factories[specialist_id] = factory

    def has(self, specialist_id: str) -> bool:
        return specialist_id in self._factories

    def create(self, spec: SpecialistSpec) -> StepExecutor:
        try:
            factory = self._factories[spec.specialist_id]
        except KeyError:
            raise ImplementationMissingError(
                f"specialist {spec.specialist_id!r} is defined in the organization "
                "but has no implementation registered (Phase 3)"
            ) from None
        return factory(spec)

    def implemented_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._factories))


def resolve_specialist(
    registry: OrganizationRegistry, description: str, task_class: TaskClass
) -> SpecialistSpec:
    """Deterministic step → specialist resolution.

    1. An explicit ``[specialist:<id>]`` tag decides (and its task class
       must match the step's — a mismatch is a planning bug, surfaced).
    2. Otherwise the description must contain the activation triggers of
       exactly one specialist in this task class.
    """
    match = SPECIALIST_TAG.match(description)
    if match:
        specialist_id = match.group(1)
        spec = registry.get(specialist_id)  # unknown id raises KeyError here
        if spec.task_class is not task_class:
            raise SpecialistRoutingError(
                f"step tagged for {specialist_id!r} ({spec.task_class.value}) but "
                f"planned as {task_class.value} — fix the plan"
            )
        return spec

    matches = registry.find_by_trigger(description, task_class)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise SpecialistRoutingError(
            f"no {task_class.value} specialist matches this step; tag it "
            "explicitly with [specialist:<id>] or refine the description"
        )
    ids = ", ".join(sorted(s.specialist_id for s in matches))
    raise SpecialistRoutingError(
        f"step matches multiple specialists ({ids}); ambiguity is never "
        "resolved by guessing — tag the step with [specialist:<id>]"
    )


class SpecialistDispatcher:
    """Prime-facing StepExecutor for one task class.

    Instantiated only when Prime activates its class (level-1 dormancy);
    instantiates a specialist implementation only when a step routes to it
    (level-2 dormancy). Implementations are cached per dispatcher lifetime —
    Prime deactivates dispatchers after each run, releasing them."""

    def __init__(
        self,
        registry: OrganizationRegistry,
        implementations: ImplementationRegistry,
        task_class: TaskClass,
    ) -> None:
        self._registry = registry
        self._implementations = implementations
        self._task_class = task_class
        self._active: dict[str, StepExecutor] = {}

    async def execute(self, run: WorkflowRun, step: StepState) -> dict[str, Any]:
        spec = resolve_specialist(
            self._registry, step.spec.description, self._task_class
        )
        executor = self._active.get(spec.specialist_id)
        if executor is None:
            executor = self._implementations.create(spec)
            self._active[spec.specialist_id] = executor
        output = await executor.execute(run, step)
        result: dict[str, Any] = dict(output) if isinstance(output, dict) else {}
        result["specialist_id"] = spec.specialist_id
        return result

    def instantiated_specialists(self) -> tuple[str, ...]:
        return tuple(sorted(self._active))


def bind_to_prime(
    prime: Prime,
    registry: OrganizationRegistry,
    implementations: ImplementationRegistry,
) -> tuple[str, ...]:
    """Register the organization's dispatchers with Prime's specialist

    registry (public API only). Returns the registered executor names.
    Prime discovers the organization exactly the way it discovers any
    specialist — nothing in Prime changes."""
    names = []
    for task_class in registry.covered_task_classes():
        name = f"{ORG_EXECUTOR_PREFIX}:{task_class.value}"
        prime.specialists.register(
            name,
            (task_class,),
            lambda tc=task_class: SpecialistDispatcher(registry, implementations, tc),
        )
        names.append(name)
    return tuple(names)


def work_item_for(
    registry: OrganizationRegistry,
    specialist_id: str,
    item_id: str,
    description: str,
    *,
    depends_on: tuple[str, ...] = (),
    risk: RiskLevel = RiskLevel.MEDIUM,
    optional: bool = False,
) -> WorkItem:
    """Build a Prime WorkItem addressed to one specialist.

    The step is tagged for deterministic routing, classed by the spec, gated
    by the spec's primary gate, and budgeted from the spec's declared
    context/token ceilings — the organization's token policy applied through
    Prime's existing planner, unmodified."""
    spec = registry.get(specialist_id)
    return WorkItem(
        item_id=item_id,
        description=f"[specialist:{specialist_id}] {description}",
        task_class=spec.task_class,
        depends_on=depends_on,
        gate=spec.gates[0],
        risk=risk,
        expected_context_tokens=spec.context_budget,
        expected_output_tokens=spec.token_budget - spec.context_budget,
        optional=optional,
    )
