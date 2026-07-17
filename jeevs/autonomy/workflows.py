"""Declarative workflow engine — reusable workflows in YAML, JSON, or Python.

The frozen workflow package executes a task DAG; the autonomy planner turns a
goal into one; the orchestrator runs it. This module is the *authoring*
layer on top: a declarative definition (variables, conditions, loops,
branching, retries, approvals, scheduling, human checkpoints) that
**compiles** to an :class:`jeevs.autonomy.AutonomousPlan`. Nothing new
executes — the compiled plan runs on the existing orchestrator.

Two safety commitments:

- **No arbitrary code execution.** Conditions and loop sources are evaluated
  by a restricted AST evaluator (:func:`safe_eval`) that permits only
  literals, variable references, comparisons, boolean logic, membership, and
  arithmetic — never calls, attribute access, imports, or name binding. A
  declarative workflow cannot run code.
- **Honest scope on scheduling.** A definition may *carry* a schedule, and
  the compiled workflow exposes it, but triggering is delegated to the
  platform's scheduler (Routines/cron) — this module compiles and validates;
  it does not run a clock.
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from jeevs.autonomy.planner import (
    AutonomousPlan,
    GoalPlanner,
    StructuredDecomposer,
    TaskSpec,
)
from jeevs.governance import RiskLevel
from jeevs.routing import TaskClass


class WorkflowError(ValueError):
    """A workflow definition is invalid or cannot be compiled."""


# -- safe expression evaluation -------------------------------------------------

_ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.UnaryOp, ast.BinOp, ast.Compare,
    ast.Name, ast.Load, ast.Constant, ast.List, ast.Tuple, ast.Set,
    ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.FloorDiv,
)


def safe_eval(expression: str, variables: dict[str, Any]) -> Any:
    """Evaluate a restricted expression against ``variables``.

    Permits literals, variable names, comparisons, boolean logic, membership,
    and arithmetic. Rejects everything else (calls, attributes, imports) — a
    workflow condition can inspect variables but never run code."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise WorkflowError(f"invalid expression {expression!r}: {exc}") from exc
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise WorkflowError(
                f"expression {expression!r} uses a disallowed construct "
                f"({type(node).__name__})")
        if isinstance(node, ast.Name) and node.id not in variables:
            raise WorkflowError(
                f"expression {expression!r} references undefined variable "
                f"{node.id!r}")
    return eval(compile(tree, "<workflow-expr>", "eval"),  # noqa: S307 — AST-gated
                {"__builtins__": {}}, dict(variables))


# -- definition schema ----------------------------------------------------------

class WorkflowStep(BaseModel):
    """One declared step. Compiles to one task (or many, if looped)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    description: str
    task_class: str = "code_generation"
    specialist_id: str = ""
    depends_on: list[str] = Field(default_factory=list)
    when: str = ""                      # condition expression; empty = always
    for_each: str = ""                  # expression yielding an iterable
    loop_var: str = "item"              # name bound to each element
    risk: str = "medium"
    gate: str | None = None
    approval: bool = False              # human checkpoint before this task
    context_tokens: int = 2_000
    output_tokens: int = 1_000


class WorkflowDefinition(BaseModel):
    """A reusable workflow: variables, steps, and an optional schedule."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    variables: dict[str, Any] = Field(default_factory=dict)
    steps: list[WorkflowStep] = Field(min_length=1)
    schedule: str = ""                  # cron/interval; triggering is delegated

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowDefinition:
        return cls.model_validate(data)

    @classmethod
    def from_yaml(cls, text: str) -> WorkflowDefinition:
        parsed = yaml.safe_load(text)
        if not isinstance(parsed, dict):
            raise WorkflowError("workflow YAML must be a mapping")
        return cls.from_dict(parsed)

    @classmethod
    def from_json(cls, text: str) -> WorkflowDefinition:
        return cls.from_dict(json.loads(text))


# -- Python authoring API -------------------------------------------------------

class WorkflowBuilder:
    """Fluent Python definition — the third authoring format."""

    def __init__(self, name: str, *, description: str = "",
                 schedule: str = "") -> None:
        self._name = name
        self._description = description
        self._schedule = schedule
        self._variables: dict[str, Any] = {}
        self._steps: list[WorkflowStep] = []

    def variable(self, key: str, value: Any) -> WorkflowBuilder:
        self._variables[key] = value
        return self

    def step(self, step_id: str, description: str, *,
             task_class: str = "code_generation", specialist_id: str = "",
             depends_on: tuple[str, ...] = (), when: str = "",
             for_each: str = "", loop_var: str = "item", risk: str = "medium",
             gate: str | None = None, approval: bool = False) -> WorkflowBuilder:
        self._steps.append(WorkflowStep(
            id=step_id, description=description, task_class=task_class,
            specialist_id=specialist_id, depends_on=list(depends_on), when=when,
            for_each=for_each, loop_var=loop_var, risk=risk, gate=gate,
            approval=approval))
        return self

    def build(self) -> WorkflowDefinition:
        return WorkflowDefinition(
            name=self._name, description=self._description,
            variables=self._variables, steps=self._steps,
            schedule=self._schedule)


# -- compilation ----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class CompiledWorkflow:
    """The result of compiling a definition against a set of variables."""

    name: str
    plan: AutonomousPlan
    approvals: tuple[str, ...]          # task ids that are human checkpoints
    skipped: tuple[str, ...]            # steps excluded by their condition
    schedule: str
    variables: dict[str, Any]

    @property
    def requires_human_checkpoint(self) -> bool:
        return bool(self.approvals)


def _to_risk(name: str) -> RiskLevel:
    key = name.strip().upper()
    if key not in RiskLevel.__members__:
        raise WorkflowError(f"invalid risk {name!r}")
    return RiskLevel[key]


def _to_task_class(name: str) -> TaskClass:
    try:
        return TaskClass(name)
    except ValueError as exc:
        raise WorkflowError(f"invalid task_class {name!r}") from exc


async def compile_workflow(definition: WorkflowDefinition, *,
                           variables: dict[str, Any] | None = None
                           ) -> CompiledWorkflow:
    """Expand a definition into an executable plan.

    Merges caller variables over the definition's defaults, evaluates
    conditions (``when``), unrolls loops (``for_each``), maps dependencies
    across expansion, and records approvals and skips."""
    ctx = {**definition.variables, **(variables or {})}
    task_specs: list[TaskSpec] = []
    approvals: list[str] = []
    skipped: list[str] = []
    # step id -> the concrete task ids it produced (for dependency mapping).
    produced: dict[str, list[str]] = {}

    for step in definition.steps:
        if step.when and not _truthy(safe_eval(step.when, ctx)):
            skipped.append(step.id)
            produced[step.id] = []
            continue

        deps = _resolve_deps(step.depends_on, produced, step.id)

        if step.for_each:
            items = safe_eval(step.for_each, ctx)
            if not isinstance(items, (list, tuple, set)):
                raise WorkflowError(
                    f"step {step.id!r}: for_each must yield a list, got "
                    f"{type(items).__name__}")
            ids = []
            for index, item in enumerate(sorted(items) if isinstance(items, set)
                                         else items):
                task_id = f"{step.id}-{index}"
                loop_ctx = {**ctx, step.loop_var: item}
                task_specs.append(_build_spec(step, task_id, deps, loop_ctx))
                if step.approval:
                    approvals.append(task_id)
                ids.append(task_id)
            produced[step.id] = ids
        else:
            task_specs.append(_build_spec(step, step.id, deps, ctx))
            if step.approval:
                approvals.append(step.id)
            produced[step.id] = [step.id]

    if not task_specs:
        raise WorkflowError(
            "workflow compiled to zero tasks (every step was skipped)")

    plan = await GoalPlanner(StructuredDecomposer(task_specs)).plan(
        definition.description or definition.name)
    return CompiledWorkflow(
        name=definition.name, plan=plan, approvals=tuple(approvals),
        skipped=tuple(skipped), schedule=definition.schedule, variables=ctx)


def _resolve_deps(declared: list[str], produced: dict[str, list[str]],
                  step_id: str) -> tuple[str, ...]:
    resolved: list[str] = []
    for dep in declared:
        if dep not in produced:
            raise WorkflowError(
                f"step {step_id!r} depends on {dep!r}, which is not defined "
                "before it")
        # A dependency on a looped step means "after all its iterations".
        # A dependency on a skipped step is vacuously satisfied (dropped).
        resolved.extend(produced[dep])
    return tuple(resolved)


def _build_spec(step: WorkflowStep, task_id: str, deps: tuple[str, ...],
                ctx: dict[str, Any]) -> TaskSpec:
    try:
        description = step.description.format(**ctx)
    except (KeyError, IndexError) as exc:
        raise WorkflowError(
            f"step {step.id!r}: description references undefined variable "
            f"{exc}") from exc
    return TaskSpec(
        task_id=task_id, description=description,
        task_class=_to_task_class(step.task_class),
        depends_on=deps, specialist_id=step.specialist_id,
        context_tokens=step.context_tokens, output_tokens=step.output_tokens,
        risk=_to_risk(step.risk), gate=step.gate)


def _truthy(value: Any) -> bool:
    return bool(value)


__all__ = [
    "CompiledWorkflow",
    "WorkflowBuilder",
    "WorkflowDefinition",
    "WorkflowError",
    "WorkflowStep",
    "compile_workflow",
    "safe_eval",
]
