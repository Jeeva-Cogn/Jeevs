"""Assembly validation and the end-to-end Prime integration."""

import pytest

from jeevs.agents import AssemblyError, build_implementations, validate_assembly
from jeevs.agents.capabilities import CapabilityKit
from jeevs.organization import bind_to_prime, load_organization, work_item_for
from jeevs.prime import DirectiveOutcome, Objective, Prime, PrimeServices
from jeevs.quality import QualityGate
from jeevs.skills import load_library

from tests.agents.conftest import FakeCognition, make_kit
from tests.conftest import LedgerVerifier, RequireEvidenceCriterion, make_config


def test_assembly_validates_and_covers_every_specialist(org, library, kit) -> None:
    compositions = validate_assembly(org, library, kit)
    assert set(compositions) == {s.specialist_id for s in org.specialists()}
    assert len(compositions) == 35


def test_assembly_reports_missing_capabilities(org, library) -> None:
    empty_kit = CapabilityKit({})
    with pytest.raises(AssemblyError) as excinfo:
        validate_assembly(org, library, empty_kit)
    assert any("not provided" in p for p in excinfo.value.problems)


def test_registry_is_fully_populated(org, library, kit, cognition) -> None:
    registry = build_implementations(org, library, kit, cognition)
    assert len(registry.implemented_ids()) == 35
    executor = registry.create(org.get("fastapi-runtime-specialist"))
    assert executor is not None


async def test_directive_through_real_specialist_implementations(
    org, library, cognition, capability_log
) -> None:
    """The full stack: Prime -> organization dispatchers -> real specialist

    executors (fake capabilities/cognition at the seams) -> verified report."""
    kit = make_kit(capability_log)
    implementations = build_implementations(org, library, kit, cognition)

    services = PrimeServices.standard(make_config())
    services.verifiers.register(LedgerVerifier())
    for gate in ("code-change", "api-endpoint", "mobile-build", "document"):
        services.gates.register(QualityGate(gate, [RequireEvidenceCriterion()]))
    prime = Prime(services)
    bind_to_prime(prime, org, implementations)
    await prime.start()

    report = await prime.handle(Objective(
        statement="design and implement the invoices API",
        # A claim only the FINAL step produces — otherwise Prime's early-stop
        # correctly skips downstream work the moment criteria verify.
        success_criteria=("route conforms: GET /api/v1/resource -> 200",),
        work_items=(
            work_item_for(org, "api-contract-architect", "contract",
                          "design the invoices api contract for tenants"),
            work_item_for(org, "fastapi-runtime-specialist", "implement",
                          "implement the invoices routes per the contract",
                          depends_on=("contract",)),
        ),
        project="invoice-api",
    ))
    assert report.outcome is DirectiveOutcome.COMPLETED, report.summary
    contract_step = next(s for s in report.steps if s.step_id == "contract")
    assert contract_step.status == "succeeded"
    # The specialist's spec budgets flowed through Prime's planner and the
    # actual spend (from cognition usage) landed in the report.
    assert report.spend is not None and report.spend.actual_tokens > 0
    # Dependency outputs reached the downstream specialist (its cognition
    # request carried the upstream result).
    implement_calls = [c for c in cognition.calls
                       if c.purpose == "implement-fastapi-endpoints"]
    assert implement_calls
    assert "contract" in implement_calls[0].inputs["dependency_outputs"]


async def test_specialist_failure_reaches_the_report_honestly(
    org, library, cognition
) -> None:
    log: list[tuple[str, str]] = []
    kit = make_kit(log, failures={"fastapi-tools.validate_openapi"})
    implementations = build_implementations(org, library, kit, cognition)
    services = PrimeServices.standard(make_config())
    services.verifiers.register(LedgerVerifier())
    services.gates.register(QualityGate("document", []))
    prime = Prime(services)
    bind_to_prime(prime, org, implementations)
    await prime.start()

    report = await prime.handle(Objective(
        statement="design the contract",
        success_criteria=("the contract validates as OpenAPI",),
        work_items=(
            work_item_for(org, "api-contract-architect", "contract",
                          "design the contract"),
        ),
    ))
    assert report.outcome is DirectiveOutcome.FAILED
    assert "FAILED" in report.failure_reason
    assert "validates as OpenAPI" in report.failure_reason
