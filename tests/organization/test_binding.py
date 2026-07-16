"""Organization ↔ Prime integration: discovery, routing, dormancy, budgets.

These tests prove the Phase 2.5 acceptance criteria: Prime discovers the
organization through the registry, no specialist executes until Prime
activates its path, routing is deterministic, gaps fail honestly, and spec
budgets flow through Prime's unmodified planner.
"""

from pathlib import Path

import pytest

from jeevs.organization import (
    ImplementationMissingError,
    ImplementationRegistry,
    OrganizationRegistry,
    SpecialistRoutingError,
    bind_to_prime,
    load_organization,
    render_directory,
    resolve_specialist,
    work_item_for,
)
from jeevs.prime import DirectiveOutcome, Objective, Prime, PrimeServices
from jeevs.quality import QualityGate
from jeevs.routing import TaskClass

from tests.conftest import LedgerVerifier, RequireEvidenceCriterion, make_config


@pytest.fixture(scope="module")
def org() -> OrganizationRegistry:
    return load_organization()


class RecordingImplementation:
    """Stub specialist implementation that records its own lifecycle."""

    def __init__(self, spec, log: list[str]) -> None:
        self.spec = spec
        self.log = log
        log.append(f"created:{spec.specialist_id}")

    async def execute(self, run, step):
        self.log.append(f"executed:{self.spec.specialist_id}:{step.spec.step_id}")
        return {
            "claims": [f"claim {step.spec.step_id}"],
            "usage": {"input_tokens": 100, "output_tokens": 40},
        }


@pytest.fixture
def implementations(org: OrganizationRegistry):
    log: list[str] = []
    registry = ImplementationRegistry()
    for spec in org.specialists():
        registry.register(
            spec.specialist_id,
            lambda spec=spec: RecordingImplementation(spec, log),
        )
    return registry, log


@pytest.fixture
async def prime(org: OrganizationRegistry, implementations) -> Prime:
    registry, _ = implementations
    services = PrimeServices.standard(make_config())
    services.verifiers.register(LedgerVerifier())
    for gate in ("code-change", "api-endpoint", "mobile-build", "document"):
        services.gates.register(QualityGate(gate, [RequireEvidenceCriterion()]))
    instance = Prime(services)
    bind_to_prime(instance, org, registry)
    await instance.start()
    return instance


def test_prime_discovers_the_full_organization(prime: Prime, org) -> None:
    # Every engineering task class the org covers is coverable by Prime's
    # registry — the discovery requirement.
    assert prime.specialists.missing_coverage(set(org.covered_task_classes())) == []
    names = {r.name for r in prime.specialists._records}
    assert names == {
        "organization:code_generation",
        "organization:code_review",
        "organization:deep_reasoning",
    }


def test_deterministic_routing(org: OrganizationRegistry) -> None:
    tagged = resolve_specialist(
        org, "[specialist:fastapi-runtime-specialist] build the invoices router",
        TaskClass.CODE_GENERATION,
    )
    assert tagged.specialist_id == "fastapi-runtime-specialist"

    by_trigger = resolve_specialist(
        org, "eliminate the n+1 elimination opportunity in the invoice listing",
        TaskClass.DEEP_REASONING,
    )
    assert by_trigger.specialist_id == "database-query-optimization-engineer"

    with pytest.raises(SpecialistRoutingError, match="fix the plan"):
        resolve_specialist(
            org, "[specialist:fastapi-runtime-specialist] wrong class",
            TaskClass.DEEP_REASONING,
        )
    with pytest.raises(SpecialistRoutingError, match="no code_generation specialist"):
        resolve_specialist(org, "do something unspecified", TaskClass.CODE_GENERATION)
    with pytest.raises(SpecialistRoutingError, match="multiple"):
        resolve_specialist(
            org, "fastapi endpoint work plus the authentication flow",
            TaskClass.CODE_GENERATION,
        )


async def test_directive_through_the_organization(prime: Prime, org, implementations) -> None:
    _, log = implementations
    objective = Objective(
        statement="implement and probe the invoices endpoint",
        success_criteria=("claim probe",),
        work_items=(
            work_item_for(org, "fastapi-runtime-specialist", "build",
                          "implement the invoices router per the contract"),
            work_item_for(org, "contract-testing-engineer", "probe",
                          "prove schema conformance for the invoices routes",
                          depends_on=("build",)),
        ),
        project="invoice-api",
    )
    report = await prime.handle(objective)
    assert report.outcome is DirectiveOutcome.COMPLETED, report.summary

    # Exactly the two routed specialists were instantiated — dormancy at the
    # specialist level — and each executed its own step.
    assert log == [
        "created:fastapi-runtime-specialist",
        "executed:fastapi-runtime-specialist:build",
        "created:contract-testing-engineer",
        "executed:contract-testing-engineer:probe",
    ]
    # Dispatchers returned to dormancy with the run.
    assert prime.specialists.active_names() == []
    # Spec budgets flowed through Prime's planner into the estimates.
    fastapi_spec = org.get("fastapi-runtime-specialist")
    build_estimate = next(
        e for e in prime.directives[report.directive_id].plan.estimate.steps
        if e.step_id == "build"
    )
    assert build_estimate.context_tokens == fastapi_spec.context_budget
    assert build_estimate.total_tokens == fastapi_spec.token_budget


async def test_unimplemented_specialist_fails_honestly(org: OrganizationRegistry) -> None:
    services = PrimeServices.standard(make_config())
    services.verifiers.register(LedgerVerifier())
    services.gates.register(QualityGate("document", []))
    prime = Prime(services)
    bind_to_prime(prime, org, ImplementationRegistry())  # blueprint only, no impls
    await prime.start()

    objective = Objective(
        statement="model the threats on the new integration",
        success_criteria=("claim model",),
        work_items=(
            work_item_for(org, "threat-modeling-engineer", "model",
                          "threat model the payment webhook surface"),
        ),
    )
    report = await prime.handle(objective)
    assert report.outcome is DirectiveOutcome.FAILED
    assert "threat-modeling-engineer" in report.failure_reason
    assert "no implementation registered" in report.failure_reason


def test_directory_document_matches_the_catalog(org: OrganizationRegistry) -> None:
    committed = Path("docs/architecture/organization-directory.md").read_text(
        encoding="utf-8"
    )
    assert committed == render_directory(org)
