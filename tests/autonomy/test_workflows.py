"""Declarative workflow engine: formats, variables, conditions, loops,

branching, approvals, safe evaluation, and end-to-end execution."""

import pytest

from jeevs.autonomy import (
    AutonomousOrchestrator,
    ExecutionStatus,
    WorkflowBuilder,
    WorkflowDefinition,
    WorkflowError,
    compile_workflow,
    safe_eval,
)
from tests.autonomy.test_orchestrator import RecordingRunner

YAML_DEF = """
name: ship-api
description: design and ship the invoices API
variables:
  env: prod
  services: [invoices, billing]
steps:
  - id: contract
    description: design the API contract
    task_class: deep_reasoning
    risk: medium
  - id: implement
    description: implement {env} routes
    task_class: code_generation
    depends_on: [contract]
  - id: deploy
    description: deploy to {env}
    task_class: code_generation
    depends_on: [implement]
    when: env == "prod"
    approval: true
    risk: high
"""


# -- safe evaluation ------------------------------------------------------------

def test_safe_eval_permits_expressions() -> None:
    v = {"env": "prod", "count": 5, "items": [1, 2, 3]}
    assert safe_eval("env == 'prod'", v) is True
    assert safe_eval("count > 3 and count < 10", v) is True
    assert safe_eval("2 in items", v) is True
    assert safe_eval("count * 2", v) == 10


def test_safe_eval_rejects_code_execution() -> None:
    with pytest.raises(WorkflowError, match="disallowed construct"):
        safe_eval("__import__('os').system('ls')", {})
    with pytest.raises(WorkflowError, match="disallowed construct"):
        safe_eval("open('/etc/passwd')", {})
    with pytest.raises(WorkflowError, match="disallowed construct"):
        safe_eval("(1).__class__", {})


def test_safe_eval_rejects_undefined_variable() -> None:
    with pytest.raises(WorkflowError, match="undefined variable"):
        safe_eval("mystery > 3", {})


# -- formats --------------------------------------------------------------------

async def test_yaml_definition_compiles() -> None:
    definition = WorkflowDefinition.from_yaml(YAML_DEF)
    compiled = await compile_workflow(definition)
    ids = [t.task_id for t in compiled.plan.tasks]
    assert ids == ["contract", "implement", "deploy"]
    # Variable interpolation happened.
    assert compiled.plan.task("implement").description == "implement prod routes"
    # Approval recorded as a human checkpoint.
    assert compiled.approvals == ("deploy",)
    assert compiled.requires_human_checkpoint


async def test_json_definition_compiles() -> None:
    definition = WorkflowDefinition.from_json(
        '{"name": "w", "steps": [{"id": "a", "description": "do a"}]}')
    compiled = await compile_workflow(definition)
    assert [t.task_id for t in compiled.plan.tasks] == ["a"]


async def test_python_builder() -> None:
    definition = (WorkflowBuilder("build", description="build it")
                  .variable("target", "web")
                  .step("compile", "compile {target}", task_class="code_generation")
                  .step("test", "test", depends_on=("compile",), approval=True)
                  .build())
    compiled = await compile_workflow(definition)
    assert compiled.plan.task("compile").description == "compile web"
    assert compiled.approvals == ("test",)


# -- conditions / branching -----------------------------------------------------

async def test_condition_skips_step() -> None:
    definition = WorkflowDefinition.from_yaml(YAML_DEF)
    compiled = await compile_workflow(definition, variables={"env": "staging"})
    # deploy's `when: env == "prod"` is false → skipped.
    assert "deploy" in compiled.skipped
    assert [t.task_id for t in compiled.plan.tasks] == ["contract", "implement"]


async def test_dependency_on_skipped_step_is_dropped() -> None:
    definition = WorkflowDefinition(
        name="w",
        variables={"flag": False},
        steps=[
            {"id": "optional", "description": "maybe", "when": "flag"},
            {"id": "always", "description": "always", "depends_on": ["optional"]},
        ],
    )
    compiled = await compile_workflow(definition)
    assert "optional" in compiled.skipped
    # `always` still runs; its dep on the skipped step is vacuously satisfied.
    assert compiled.plan.task("always").depends_on == ()


# -- loops ----------------------------------------------------------------------

async def test_for_each_unrolls_a_step() -> None:
    definition = WorkflowDefinition(
        name="w",
        variables={"services": ["invoices", "billing", "auth"]},
        steps=[{
            "id": "scan", "description": "scan {svc}", "for_each": "services",
            "loop_var": "svc",
        }],
    )
    compiled = await compile_workflow(definition)
    ids = [t.task_id for t in compiled.plan.tasks]
    assert ids == ["scan-0", "scan-1", "scan-2"]
    assert compiled.plan.task("scan-0").description == "scan invoices"


async def test_dependency_on_looped_step_fans_in() -> None:
    definition = WorkflowDefinition(
        name="w",
        variables={"parts": ["x", "y"]},
        steps=[
            {"id": "build", "description": "build {p}", "for_each": "parts",
             "loop_var": "p"},
            {"id": "assemble", "description": "assemble", "depends_on": ["build"]},
        ],
    )
    compiled = await compile_workflow(definition)
    # assemble depends on all iterations of build.
    assert set(compiled.plan.task("assemble").depends_on) == {"build-0", "build-1"}


async def test_for_each_requires_a_list() -> None:
    definition = WorkflowDefinition(
        name="w", variables={"x": 3},
        steps=[{"id": "s", "description": "d", "for_each": "x"}])
    with pytest.raises(WorkflowError, match="must yield a list"):
        await compile_workflow(definition)


# -- validation -----------------------------------------------------------------

async def test_forward_dependency_rejected() -> None:
    definition = WorkflowDefinition(
        name="w",
        steps=[{"id": "a", "description": "d", "depends_on": ["b"]},
               {"id": "b", "description": "d"}])
    with pytest.raises(WorkflowError, match="not defined before it"):
        await compile_workflow(definition)


async def test_all_steps_skipped_is_an_error() -> None:
    definition = WorkflowDefinition(
        name="w", variables={"flag": False},
        steps=[{"id": "a", "description": "d", "when": "flag"}])
    with pytest.raises(WorkflowError, match="zero tasks"):
        await compile_workflow(definition)


async def test_schedule_is_carried_but_not_run() -> None:
    definition = WorkflowDefinition(
        name="nightly", schedule="0 2 * * *",
        steps=[{"id": "a", "description": "d"}])
    compiled = await compile_workflow(definition)
    assert compiled.schedule == "0 2 * * *"


# -- end to end -----------------------------------------------------------------

async def test_compiled_workflow_executes_on_the_orchestrator() -> None:
    definition = WorkflowDefinition.from_yaml(YAML_DEF)
    compiled = await compile_workflow(definition)
    runner = RecordingRunner()
    result = await AutonomousOrchestrator(runner).execute(compiled.plan)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runner.order == ["contract", "implement", "deploy"]
