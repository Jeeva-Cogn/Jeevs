"""Intelligence: live collection from a real directive, analytics answers,

and the dashboard."""

import pytest

from jeevs.agents import build_implementations
from jeevs.intelligence import (
    AnalyticsEngine,
    BudgetKind,
    IntelligenceCollector,
    ObservationStore,
    render_dashboard,
)
from jeevs.organization import bind_to_prime, load_organization, work_item_for
from jeevs.prime import DirectiveOutcome, Objective, Prime, PrimeServices
from jeevs.quality import QualityGate
from jeevs.skills import load_library

from tests.agents.conftest import FakeCognition, make_kit
from tests.conftest import LedgerVerifier, RequireEvidenceCriterion, make_config


@pytest.fixture(scope="module")
def org():
    return load_organization()


@pytest.fixture(scope="module")
def library():
    return load_library()


async def observed_directive(org, library) -> tuple[ObservationStore, str]:
    """Run one real directive through Prime + specialists and collect it."""
    log: list[tuple[str, str]] = []
    kit = make_kit(log)
    implementations = build_implementations(org, library, kit, FakeCognition())
    services = PrimeServices.standard(make_config())
    services.verifiers.register(LedgerVerifier())
    for gate in ("code-change", "api-endpoint", "mobile-build", "document"):
        services.gates.register(QualityGate(gate, [RequireEvidenceCriterion()]))
    prime = Prime(services)
    bind_to_prime(prime, org, implementations)
    await prime.start()

    store = ObservationStore()
    collector = IntelligenceCollector(store, org)
    collector.attach(services.bus)
    report = await prime.handle(Objective(
        statement="design and implement the invoices API",
        success_criteria=("route conforms: GET /api/v1/resource -> 200",),
        work_items=(
            work_item_for(org, "api-contract-architect", "contract",
                          "design the invoices api contract"),
            work_item_for(org, "fastapi-runtime-specialist", "implement",
                          "implement the invoices routes per the contract",
                          depends_on=("contract",)),
        ),
        project="invoice-api",
    ))
    assert report.outcome is DirectiveOutcome.COMPLETED
    collector.ingest_directive(prime, report.directive_id)
    collector.detach()
    return store, report.directive_id


async def test_collection_and_analytics_answer_the_questions(org, library) -> None:
    store, directive_id = await observed_directive(org, library)
    assert len(store.steps) == 2
    analytics = AnalyticsEngine(store, library=library)

    consumers = dict(analytics.token_consumers())
    assert set(consumers) == {"api-contract-architect", "fastapi-runtime-specialist"}
    assert all(tokens > 0 for tokens in consumers.values())

    slowest = analytics.slowest_directives()
    assert slowest[0][0] == directive_id

    costs = dict(analytics.cost_by_directive())
    assert costs[directive_id] > 0

    pairs = analytics.collaboration_pairs()
    assert pairs[0][0] == ("api-contract-architect", "fastapi-runtime-specialist")

    usage = dict(analytics.skill_usage())
    assert usage["api-contract-design"] >= 2  # consumed by both compositions
    unused = analytics.unused_skills()
    assert "redis-caching" in unused  # untouched by this directive, honestly

    # Budgets observed with readings, none exceeded on the happy path.
    readings = [r for step in store.steps for r in step.budgets]
    assert {r.kind for r in readings} >= {BudgetKind.TOKEN, BudgetKind.REASONING,
                                          BudgetKind.EXECUTION}
    assert analytics.budget_exceedances() == []

    assert analytics.clarification_rate() == 0.0
    assert analytics.gate_rejections() == []


async def test_dashboard_renders_every_section(org, library) -> None:
    store, _ = await observed_directive(org, library)
    analytics = AnalyticsEngine(store, library=library)
    dashboard = render_dashboard(store, analytics)
    for heading in (
        "# Engineering Intelligence Dashboard",
        "## Workflow analytics", "## Specialist analytics",
        "## Skill analytics", "## Plugin analytics",
        "## Token & context analytics",
        "## Verification & quality analytics", "## Project analytics",
    ):
        assert heading in dashboard
    assert "api-contract-architect" in dashboard
    assert "_no data yet_" in dashboard  # empty sections say so, never fake


def test_standards_violation_extraction() -> None:
    from jeevs.intelligence.records import StepObservation

    store = ObservationStore()
    store.add_step(StepObservation(
        directive_id="d1", step_id="s1", specialist_id="x", task_class="code_generation",
        model_id="claude-sonnet-5", succeeded=False, attempts=2, duration_ms=10,
        tokens_spent=100, cognition_calls=1, capability_calls=1,
        skills_consumed=(), gate="code-change", gate_passed=False,
        failure_reason="gate blocked: unbounded list endpoint (API-10); "
                       "naive timestamp (DB-2); also API-10 again elsewhere",
    ))
    analytics = AnalyticsEngine(store)
    assert analytics.standards_violations() == [("API-10", 2), ("DB-2", 1)]
    assert analytics.gate_rejections() == [("code-change", 1)]
