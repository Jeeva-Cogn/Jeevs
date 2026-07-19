"""Companion surface: bus-backed feed, real approvals, project status."""

import asyncio
from pathlib import Path

import pytest

from jeevs.interface import CompanionFeed, RecordingPushChannel
from jeevs.prime import EscalationKind, SelfResolutionError
from tests.conftest import wait_for_escalation
from tests.delivery.conftest import (
    DeliveryStubExecutor,
    delivery_config,
    delivery_scripts,
    make_director,
    make_prime,
)
from tests.delivery.test_director import todo_request
from tests.delivery.test_portfolio_background import make_portfolio


async def test_feed_is_backed_by_the_real_event_bus(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(delivery_scripts())
    prime, services = await make_prime(executor)
    push = RecordingPushChannel()
    feed = CompanionFeed(prime=prime, push=push)
    feed.attach(services.bus)

    director = make_director(prime, services, tmp_path)
    report = await director.deliver(todo_request())
    feed.detach()

    assert report.completed
    kinds = {item.kind for item in feed.items}
    assert "prime.directive.received" in kinds
    assert "prime.report.issued" in kinds
    assert "prime.directive.completed" in kinds
    # A clean delivery pushes nothing urgent to the phone.
    assert push.pushed == []

    snapshot = feed.snapshot()
    assert snapshot["unread_urgent"] == 0
    assert snapshot["feed"]  # the phone payload carries the recent items


async def test_failures_push_urgently(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(
        delivery_scripts(), fail_times={"module-api": 5}
    )
    prime, services = await make_prime(executor)
    push = RecordingPushChannel()
    feed = CompanionFeed(prime=prime, push=push)
    feed.attach(services.bus)
    report = await make_director(prime, services, tmp_path).deliver(
        todo_request())
    feed.detach()

    assert not report.completed
    assert push.pushed, "a failed directive must reach the push channel"
    assert push.pushed[-1].kind == "prime.directive.failed"
    assert push.pushed[-1].priority == "urgent"
    assert feed.feed(priority="urgent")


async def test_approvals_use_primes_operator_surface() -> None:
    from jeevs.governance import RiskLevel
    from jeevs.prime import Objective, Prime, PrimeServices, WorkItem
    from jeevs.quality import QualityGate
    from jeevs.routing import TaskClass
    from tests.conftest import LedgerVerifier, RequireEvidenceCriterion

    services = PrimeServices.standard(delivery_config())
    services.verifiers.register(LedgerVerifier())
    services.gates.register(QualityGate("code-change",
                                        [RequireEvidenceCriterion()]))
    prime = Prime(services)
    executor = DeliveryStubExecutor({})
    prime.specialists.register("stub", (TaskClass.CODE_GENERATION,),
                               lambda: executor)
    await prime.start()

    feed = CompanionFeed(prime=prime)
    feed.attach(services.bus)

    # A CRITICAL-risk step escalates to the operator; approve it by phone.
    objective = Objective(
        statement="deploy the fix",
        success_criteria=("claim risky",),
        work_items=(WorkItem("risky", "claim risky deploy",
                             TaskClass.CODE_GENERATION,
                             risk=RiskLevel.CRITICAL),),
    )
    handling = asyncio.ensure_future(prime.handle(objective))

    # A CRITICAL plan first needs plan approval, then the step itself
    # escalates under governance — both surface on the companion.
    plan_escalation = await wait_for_escalation(
        prime, EscalationKind.PLAN_APPROVAL)
    approvals = feed.pending_approvals()
    assert approvals and approvals[0]["escalation_id"] == \
        plan_escalation.escalation_id

    # Prime cannot approve itself through the companion either.
    with pytest.raises(SelfResolutionError):
        feed.approve(plan_escalation.escalation_id, by="prime")
    feed.approve(plan_escalation.escalation_id, by="operator@phone",
                 note="plan approved from mobile")

    step_escalation = await wait_for_escalation(
        prime, EscalationKind.GOVERNANCE_ACTION)
    feed.approve(step_escalation.escalation_id, by="operator@phone",
                 note="step approved from mobile")
    report = await handling
    feed.detach()
    assert report.outcome.value == "completed"
    assert feed.pending_approvals() == ()


async def test_project_status_passthrough(tmp_path: Path) -> None:
    portfolio, _ = await make_portfolio(tmp_path)
    await portfolio.deliver("todo-app", todo_request())
    feed = CompanionFeed(portfolio=portfolio)
    projects = feed.project_status()
    assert [p["project_id"] for p in projects] == ["crm", "todo-app"]
    assert projects[1]["deliveries"] == 1
