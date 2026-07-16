"""End-to-end directive pipeline through Prime.handle().

These tests exercise the real wiring: governance, hooks, context assembly,
routing, the token ledger, verification, gates, escalation, and reporting —
with stub specialists at the executor seam (exactly where Phase 3 agents
plug in).
"""

import asyncio

import pytest

from jeevs.events import Event
from jeevs.governance import ActionRequest, RiskLevel, Verdict
from jeevs.hooks import HookPoint
from jeevs.prime import (
    DirectiveOutcome,
    DirectivePhase,
    EscalationKind,
    Objective,
    Prime,
    PrimeBusyError,
    SelfResolutionError,
)
from jeevs.routing import TaskClass
from jeevs.workflow import StepStatus

from tests.conftest import (
    LedgerVerifier,
    ScriptedExecutor,
    item,
    objective,
    wait_for_escalation,
)


def _directive(prime: Prime):
    assert len(prime.directives) == 1
    return next(iter(prime.directives.values()))


async def test_successful_directive_end_to_end(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    events: list[Event] = []
    prime._services.bus.subscribe("*", events.append)

    report = await prime.handle(objective(
        item("build"),
        item("final", depends_on=("build",), gate="code-change"),
    ))

    assert report.outcome is DirectiveOutcome.COMPLETED
    directive = _directive(prime)
    assert directive.phase is DirectivePhase.COMPLETED
    assert executor.calls == {"build": 1, "final": 1}
    # Success criteria verified with evidence.
    assert all(criterion.satisfied for criterion in report.criteria)
    # Spend recorded from the specialist's reported usage (150/step).
    assert report.spend is not None
    assert report.spend.actual_tokens == 300
    assert dict(report.spend.by_model) == {"claude-sonnet-5": 300}
    # Specialists were activated for the run and are dormant again.
    assert prime.specialists.active_names() == []
    names = {event.name for event in events}
    assert "prime.specialist.activated" in names
    assert "prime.specialist.deactivated" in names
    assert "workflow.run.completed" in names
    assert "prime.report.issued" in names
    # Only the needed specialist woke: the analyst covers no planned class.
    activated = [
        e.payload["specialist"] for e in events
        if e.name == "prime.specialist.activated"
    ]
    assert activated == ["builder"]


async def test_retry_reruns_only_the_failed_step(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    executor.fail_times["flaky"] = 1  # first attempt fails, retry succeeds
    report = await prime.handle(objective(
        item("solid"),
        item("flaky", depends_on=("solid",)),
        criteria=("claim flaky",),
    ))
    assert report.outcome is DirectiveOutcome.COMPLETED
    assert executor.calls == {"solid": 1, "flaky": 2}
    flaky = next(s for s in report.steps if s.step_id == "flaky")
    assert flaky.attempts == 2


async def test_exhausted_retries_fail_the_directive(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    executor.fail_times["doomed"] = 99
    report = await prime.handle(objective(item("doomed"), criteria=("claim doomed",)))
    assert report.outcome is DirectiveOutcome.FAILED
    assert "doomed" in report.failure_reason
    # max_step_retries=1 in the test config: initial attempt + one retry.
    assert executor.calls["doomed"] == 2
    assert _directive(prime).phase is DirectivePhase.FAILED


async def test_early_stop_once_criteria_are_satisfied(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    # Two independent steps; the criterion is proven by the first one's
    # claim, so the second must be skipped, not executed. Single-step waves
    # so the between-wave criteria check is what decides.
    prime._services.config.workflow.max_concurrent_steps = 1
    report = await prime.handle(objective(
        item("proves-it"),
        item("unneeded"),
        criteria=("claim proves-it",),
    ))
    assert report.outcome is DirectiveOutcome.COMPLETED
    assert executor.calls == {"proves-it": 1}
    skipped = next(s for s in report.steps if s.step_id == "unneeded")
    assert skipped.status == StepStatus.SKIPPED.value


async def test_governance_escalation_pauses_and_resumes(prime: Prime) -> None:
    task = asyncio.create_task(prime.handle(objective(
        item("release", risk=RiskLevel.HIGH),
        criteria=("claim release",),
    )))
    # A HIGH-risk step makes the *plan* escalate first; approving the plan is
    # not approving the risky action — that escalates again at execution.
    plan_approval = await wait_for_escalation(prime, EscalationKind.PLAN_APPROVAL)
    prime.resolve_escalation(plan_approval.escalation_id, approved=True, resolver="operator")
    escalation = await wait_for_escalation(prime, EscalationKind.GOVERNANCE_ACTION)
    assert _directive(prime).phase is DirectivePhase.ESCALATED
    assert prime.health().status.value == "degraded"

    with pytest.raises(SelfResolutionError):
        prime.resolve_escalation(escalation.escalation_id, approved=True, resolver="prime")

    prime.resolve_escalation(
        escalation.escalation_id, approved=True, resolver="operator",
        note="release approved",
    )
    report = await asyncio.wait_for(task, timeout=5)
    assert report.outcome is DirectiveOutcome.COMPLETED
    assert any("approved by operator" in line for line in report.escalations)


async def test_refused_escalation_blocks_the_step(prime: Prime) -> None:
    task = asyncio.create_task(prime.handle(objective(
        item("risky", risk=RiskLevel.HIGH),
        criteria=("claim risky",),
    )))
    plan_approval = await wait_for_escalation(prime, EscalationKind.PLAN_APPROVAL)
    prime.resolve_escalation(plan_approval.escalation_id, approved=True, resolver="operator")
    escalation = await wait_for_escalation(prime, EscalationKind.GOVERNANCE_ACTION)
    prime.resolve_escalation(
        escalation.escalation_id, approved=False, resolver="operator", note="not now",
    )
    report = await asyncio.wait_for(task, timeout=5)
    assert report.outcome is DirectiveOutcome.FAILED
    assert "refused" in report.failure_reason
    risky = next(s for s in report.steps if s.step_id == "risky")
    assert risky.status == StepStatus.BLOCKED.value


async def test_plan_approval_flow(prime: Prime) -> None:
    big = objective(
        item("bulk", expected_context_tokens=140_000, expected_output_tokens=20_000,
             task_class=TaskClass.SUMMARIZATION),
        criteria=("claim bulk",),
    )
    task = asyncio.create_task(prime.handle(big))
    escalation = await wait_for_escalation(prime, EscalationKind.PLAN_APPROVAL)
    assert _directive(prime).phase is DirectivePhase.AWAITING_APPROVAL
    prime.resolve_escalation(escalation.escalation_id, approved=True, resolver="operator")
    report = await asyncio.wait_for(task, timeout=5)
    assert report.outcome is DirectiveOutcome.COMPLETED


async def test_refused_plan_cancels_without_execution(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    big = objective(
        item("bulk", expected_context_tokens=140_000, expected_output_tokens=20_000,
             task_class=TaskClass.SUMMARIZATION),
    )
    task = asyncio.create_task(prime.handle(big))
    escalation = await wait_for_escalation(prime, EscalationKind.PLAN_APPROVAL)
    prime.resolve_escalation(
        escalation.escalation_id, approved=False, resolver="operator", note="too costly",
    )
    report = await asyncio.wait_for(task, timeout=5)
    assert report.outcome is DirectiveOutcome.CANCELLED
    assert executor.calls == {}
    assert _directive(prime).phase is DirectivePhase.CANCELLED
    assert "too costly" in report.summary or "too costly" in _directive(prime).failure_reason


async def test_unclear_objective_asks_instead_of_inventing(prime: Prime) -> None:
    report = await prime.handle(Objective(statement="make the app better"))
    assert report.outcome is DirectiveOutcome.NEEDS_CLARIFICATION
    assert report.clarifications
    assert report.steps == ()  # nothing was executed or invented


async def test_missing_specialist_fails_honestly(prime: Prime) -> None:
    report = await prime.handle(objective(
        item("think", task_class=TaskClass.DEEP_REASONING),
        criteria=("claim think",),
    ))
    assert report.outcome is DirectiveOutcome.FAILED
    assert "deep_reasoning" in report.failure_reason


async def test_unverified_claims_fail_the_step(
    prime: Prime, verifier: LedgerVerifier, executor: ScriptedExecutor
) -> None:
    verifier.fail_always.add("claim liar")
    report = await prime.handle(objective(item("liar"), criteria=("claim liar",)))
    assert report.outcome is DirectiveOutcome.FAILED
    assert "unverified claims" in report.failure_reason
    assert executor.calls["liar"] == 2  # the failure was retried, then final


async def test_gate_failure_blocks_and_reports_findings(prime: Prime) -> None:
    report = await prime.handle(objective(
        item("gated", gate="block-all"),
        criteria=("claim gated",),
    ))
    assert report.outcome is DirectiveOutcome.FAILED
    assert "scripted gate failure" in report.failure_reason
    gated = next(s for s in report.steps if s.step_id == "gated")
    assert gated.gate_passed is False


async def test_prime_conduct_is_structurally_enforced(prime: Prime) -> None:
    services = prime._services
    decision = services.policies.decide(
        ActionRequest("tool.shell.exec", RiskLevel.LOW, actor="prime")
    )
    assert decision.verdict is Verdict.DENY
    assert decision.policy == "prime-conduct"
    # The same action from a specialist is not denied by conduct rules.
    specialist = services.policies.decide(
        ActionRequest("tool.shell.exec", RiskLevel.LOW, actor="specialist:code")
    )
    assert specialist.verdict is Verdict.ALLOW
    # And the fail-closed hook backstop.
    outcome = await services.hooks.run(HookPoint.PRE_TOOL_USE, {"actor": "prime"})
    assert not outcome.allowed
    outcome = await services.hooks.run(HookPoint.PRE_TOOL_USE, {"actor": "specialist:code"})
    assert outcome.allowed


async def test_busy_prime_refuses_rather_than_queues(prime: Prime) -> None:
    prime._services.config.prime.max_active_directives = 1
    task = asyncio.create_task(prime.handle(objective(
        item("slow", risk=RiskLevel.HIGH),  # parks on plan approval
        criteria=("claim slow",),
    )))
    plan_approval = await wait_for_escalation(prime, EscalationKind.PLAN_APPROVAL)
    with pytest.raises(PrimeBusyError):
        await prime.handle(objective(item("second")))
    prime.resolve_escalation(plan_approval.escalation_id, approved=True, resolver="operator")
    step_approval = await wait_for_escalation(prime, EscalationKind.GOVERNANCE_ACTION)
    prime.resolve_escalation(step_approval.escalation_id, approved=True, resolver="operator")
    await asyncio.wait_for(task, timeout=5)


async def test_prime_boots_under_the_kernel(prime: Prime, tmp_path) -> None:
    from jeevs.config import JeevsConfig
    from jeevs.kernel import Kernel, KernelState

    config = JeevsConfig.model_validate({"kernel": {"state_dir": str(tmp_path / "state")}})
    kernel = Kernel(config)
    await prime.stop()  # kernel owns the lifecycle now
    kernel.register(prime)
    await kernel.boot()
    assert kernel.state is KernelState.RUNNING
    assert prime.health().status.value == "healthy"
    await kernel.shutdown()
    assert kernel.state is KernelState.STOPPED
