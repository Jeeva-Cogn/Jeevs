"""Specialist executors: every specialist smoke-executed, plus the

validation, failure, budget, context, and evidence behaviors of the shared
lifecycle."""

import pytest

from jeevs.agents import (
    PROCEDURES,
    BudgetViolation,
    CapabilityError,
    EvidenceViolation,
    SpecialistConstructionError,
    SpecialistExecutor,
    WorkOrderError,
)
from jeevs.agents.procedures.common import ProcedureFailure
from jeevs.routing import TaskClass
from jeevs.workflow import StepSpec, StepState, WorkflowRun, WorkflowSpec

from tests.agents.conftest import FakeCognition, make_kit


def make_step(specialist_id: str, description: str) -> tuple[WorkflowRun, StepState]:
    spec = WorkflowSpec("t", (StepSpec(
        "work", f"[specialist:{specialist_id}] {description}",
        TaskClass.CODE_GENERATION,
    ),))
    run = WorkflowRun(spec)
    return run, run.steps["work"]


def build_executor(org, library, kit, cognition, specialist_id: str) -> SpecialistExecutor:
    spec = org.get(specialist_id)
    return SpecialistExecutor(
        spec=spec,
        composition=library.compose(tuple(spec.skills)),
        kit=kit,
        cognition=cognition,
        procedure=PROCEDURES[specialist_id](),
    )


@pytest.mark.parametrize("specialist_id", sorted(PROCEDURES))
async def test_every_specialist_produces_the_output_contract(
    specialist_id, org, library, capability_log, kit, cognition
) -> None:
    executor = build_executor(org, library, kit, cognition, specialist_id)
    run, state = make_step(
        specialist_id,
        "perform the assigned work on the declared inputs: "
        "SELECT * FROM invoices WHERE tenant_id = :t (volumes attached); "
        "assembly data and ledger aggregates attached",
    )
    output = await executor.execute(run, state)

    spec = org.get(specialist_id)
    # Structured result + evidence bundle + verification metadata + metrics
    # + usage + summary: the complete output contract.
    assert output["claims"], specialist_id
    assert output["evidence"], specialist_id
    for entry in output["evidence"]:
        assert entry["kind"] in {k.value for k in spec.evidence}
    assert output["verification"]["gates"] == list(spec.gates)
    assert output["usage"]["input_tokens"] >= 0
    assert output["metrics"]["tokens_spent"] <= spec.token_budget
    assert output["metrics"]["cognition_calls"] <= {
        "minimal": 1, "standard": 2, "deep": 4
    }[spec.reasoning.value]
    assert output["summary"].startswith(spec.name)
    # Skill consumption: declared skills were actually consumed.
    if spec.skills:
        assert set(spec.skills) <= set(output["skills_consumed"]), specialist_id
    # Permission discipline: only allowed plugins were touched.
    touched = {plugin for plugin, _ in capability_log}
    assert touched <= set(spec.plugins), specialist_id


async def test_empty_work_order_fails_honestly(org, library, kit, cognition) -> None:
    executor = build_executor(org, library, kit, cognition, "api-contract-architect")
    run, state = make_step("api-contract-architect", "")
    with pytest.raises(WorkOrderError):
        await executor.execute(run, state)


async def test_failed_verification_fails_the_attempt(org, library, cognition) -> None:
    log: list[tuple[str, str]] = []
    kit = make_kit(log, failures={"python-tools.run_tests"})
    executor = build_executor(
        org, library, kit, cognition, "python-domain-modeling-engineer"
    )
    run, state = make_step("python-domain-modeling-engineer", "model the domain")
    with pytest.raises(ProcedureFailure, match="tests pass.*FAILED"):
        await executor.execute(run, state)


async def test_token_budget_is_a_ceiling(org, library, kit) -> None:
    over_budget = FakeCognition(tokens_per_call=(90_000, 50_000))
    executor = build_executor(
        org, library, kit, over_budget, "technical-documentation-engineer"
    )
    run, state = make_step("technical-documentation-engineer", "document the service")
    with pytest.raises(BudgetViolation, match="token budget exceeded"):
        await executor.execute(run, state)


async def test_reasoning_allowance_is_enforced(org, library, kit, cognition) -> None:
    # A MINIMAL-tier specialist gets exactly one cognition call; a procedure
    # that thinks twice is stopped by the meter, not by convention.
    executor = build_executor(org, library, kit, cognition, "static-analysis-engineer")
    run, state = make_step("static-analysis-engineer", "harden the analysis posture")
    output = await executor.execute(run, state)
    assert output["metrics"]["cognition_calls"] <= 1

    from jeevs.agents import WorkContext

    spec = org.get("static-analysis-engineer")
    work = WorkContext(
        spec=spec, composition=library.compose(tuple(spec.skills)),
        kit=kit, cognition=cognition, work_order="x", dependency_outputs={},
    )
    await work.generate("first")
    with pytest.raises(BudgetViolation, match="reasoning budget exhausted"):
        await work.generate("second")


async def test_context_budget_bounds_the_method(org, library, kit, cognition) -> None:
    executor = build_executor(org, library, kit, cognition, "fastapi-runtime-specialist")
    run, state = make_step("fastapi-runtime-specialist", "implement the invoices routes")
    await executor.execute(run, state)
    spec = org.get("fastapi-runtime-specialist")
    for request in cognition.calls:
        assert len(request.method) <= spec.context_budget * 4
        # Specialists never receive conversation history — only the method,
        # the work order, and structured inputs.
        assert "conversation" not in request.inputs


async def test_claims_require_declared_evidence(org, library, kit, cognition) -> None:
    from jeevs.agents import Procedure, WorkContext

    class Unevidenced(Procedure):
        specialist_id = "technical-documentation-engineer"

        async def run(self, work: WorkContext) -> None:
            work.product.claims.append("it works")  # no evidence attached

    spec = org.get("technical-documentation-engineer")
    executor = SpecialistExecutor(
        spec=spec, composition=library.compose(tuple(spec.skills)),
        kit=kit, cognition=cognition, procedure=Unevidenced(),
    )
    run, state = make_step(spec.specialist_id, "write the docs")
    with pytest.raises(EvidenceViolation, match="claim without evidence"):
        await executor.execute(run, state)


async def test_disallowed_capability_is_unreachable(org, library, kit, cognition) -> None:
    from jeevs.agents import Procedure, WorkContext

    class Overreaching(Procedure):
        specialist_id = "technical-documentation-engineer"

        async def run(self, work: WorkContext) -> None:
            work.capability("docker-tools")  # not in this specialist's plugins

    spec = org.get("technical-documentation-engineer")
    executor = SpecialistExecutor(
        spec=spec, composition=library.compose(tuple(spec.skills)),
        kit=kit, cognition=cognition, procedure=Overreaching(),
    )
    run, state = make_step(spec.specialist_id, "write the docs")
    with pytest.raises(CapabilityError, match="not in this specialist's allowed"):
        await executor.execute(run, state)


async def test_construction_validation(org, library, kit, cognition) -> None:
    spec = org.get("api-contract-architect")
    with pytest.raises(SpecialistConstructionError, match="procedure"):
        SpecialistExecutor(
            spec=spec, composition=library.compose(tuple(spec.skills)),
            kit=kit, cognition=cognition,
            procedure=PROCEDURES["data-model-architect"](),
        )
    with pytest.raises(SpecialistConstructionError, match="missing"):
        SpecialistExecutor(
            spec=spec, composition=library.compose(()),  # empty composition
            kit=kit, cognition=cognition,
            procedure=PROCEDURES["api-contract-architect"](),
        )
