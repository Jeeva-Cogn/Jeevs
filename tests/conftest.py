"""Shared fixtures: a small config, stub specialists, and stub verifiers.

The stubs model reality faithfully where it matters:

- ``LedgerVerifier`` only verifies a success criterion after some step has
  produced a matching claim — evidence exists once produced, not before —
  so early-stop and final-verification behavior is exercised honestly.
- ``ScriptedExecutor`` fails a configurable number of times per step, which
  drives the retry-only-the-failed-step tests.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from jeevs.config import JeevsConfig
from jeevs.prime import (
    EscalationKind,
    Objective,
    Prime,
    PrimeServices,
    WorkItem,
)
from jeevs.quality import Finding, QualityGate, Severity
from jeevs.routing import TaskClass
from jeevs.verification import (
    CheckOutcome,
    Claim,
    Evidence,
    EvidenceKind,
    VerificationResult,
)


def make_config(**overrides: object) -> JeevsConfig:
    base: dict[str, object] = {
        "tokens": {"session_budget": 1_000_000, "task_budget": 200_000},
        "prime": {
            "auto_approve_token_ceiling": 150_000,
            "default_step_context_tokens": 2_000,
            "default_step_output_tokens": 1_000,
            # Must exceed 1.0: the safety margin is what makes retries
            # affordable without a budget-extension escalation.
            "estimate_safety_factor": 1.5,
        },
        "workflow": {"max_step_retries": 1, "step_timeout_seconds": 5},
    }
    base.update(overrides)
    return JeevsConfig.model_validate(base)


class LedgerVerifier:
    """Verifies step claims by recording them as observations; verifies

    success criteria only against previously recorded observations."""

    name = "ledger-verifier"

    def __init__(self) -> None:
        self.observed: set[str] = set()
        self.fail_always: set[str] = set()

    def can_verify(self, claim: Claim) -> bool:
        return True

    async def verify(self, claim: Claim) -> VerificationResult:
        if claim.statement in self.fail_always:
            return VerificationResult(
                claim, CheckOutcome.FAILED, (), self.name, "scripted failure"
            )
        if claim.step_id == "success-criteria":
            if claim.statement in self.observed:
                return VerificationResult(
                    claim, CheckOutcome.PASSED,
                    (Evidence(EvidenceKind.COMMAND, f"observed: {claim.statement}"),),
                    self.name,
                )
            return VerificationResult(
                claim, CheckOutcome.INCONCLUSIVE, (), self.name, "no evidence yet"
            )
        self.observed.add(claim.statement)
        return VerificationResult(
            claim, CheckOutcome.PASSED,
            (Evidence(EvidenceKind.COMMAND, f"executed and captured: {claim.statement}"),),
            self.name,
        )


class ScriptedExecutor:
    """StepExecutor stub: per-step scripted failures, then success with

    claims equal to ``claim {step_id}`` plus any extras configured."""

    def __init__(self, fail_times: dict[str, int] | None = None,
                 extra_claims: dict[str, list[str]] | None = None) -> None:
        self.fail_times = dict(fail_times or {})
        self.extra_claims = dict(extra_claims or {})
        self.calls: dict[str, int] = {}

    async def execute(self, run, step):  # noqa: ANN001 - protocol signature
        step_id = step.spec.step_id
        self.calls[step_id] = self.calls.get(step_id, 0) + 1
        if self.calls[step_id] <= self.fail_times.get(step_id, 0):
            raise RuntimeError(f"scripted failure #{self.calls[step_id]}")
        claims = [f"claim {step_id}"] + self.extra_claims.get(step_id, [])
        return {
            "claims": claims,
            "usage": {"input_tokens": 120, "output_tokens": 30},
            "result": f"output of {step_id}",
        }


class AlwaysBlockCriterion:
    name = "always-block"

    def evaluate(self, results):  # noqa: ANN001 - protocol signature
        return [Finding(self.name, Severity.ERROR, "scripted gate failure")]


class RequireEvidenceCriterion:
    """The keystone criterion: every verification result must be backed."""

    name = "evidence-required"

    def evaluate(self, results):  # noqa: ANN001 - protocol signature
        return [
            Finding(self.name, Severity.ERROR, f"unbacked: {r.claim.statement}")
            for r in results
            if not r.is_backed
        ]


@pytest.fixture
def config() -> JeevsConfig:
    return make_config()


@pytest.fixture
def verifier() -> LedgerVerifier:
    return LedgerVerifier()


@pytest.fixture
def executor() -> ScriptedExecutor:
    return ScriptedExecutor()


@pytest.fixture
async def prime(config: JeevsConfig, verifier: LedgerVerifier,
                executor: ScriptedExecutor) -> Prime:
    services = PrimeServices.standard(config)
    services.verifiers.register(verifier)
    services.gates.register(QualityGate("code-change", [RequireEvidenceCriterion()]))
    services.gates.register(QualityGate("block-all", [AlwaysBlockCriterion()]))
    instance = Prime(services)
    instance.specialists.register(
        "builder", (TaskClass.CODE_GENERATION, TaskClass.CODE_REVIEW),
        lambda: executor,
    )
    instance.specialists.register(
        "analyst", (TaskClass.CLASSIFICATION, TaskClass.SUMMARIZATION),
        lambda: executor,
    )
    await instance.start()
    return instance


def item(item_id: str, *, depends_on: tuple[str, ...] = (),
         task_class: TaskClass = TaskClass.CODE_GENERATION,
         gate: str | None = None, **kwargs) -> WorkItem:
    return WorkItem(
        item_id=item_id,
        description=f"do the work of {item_id}",
        task_class=task_class,
        depends_on=depends_on,
        gate=gate,
        **kwargs,
    )


def objective(*items: WorkItem, criteria: tuple[str, ...] = ("claim final",),
              **kwargs) -> Objective:
    return Objective(
        statement="deliver the declared work",
        success_criteria=criteria,
        work_items=tuple(items),
        project="test-project",
        **kwargs,
    )


async def wait_for_escalation(prime: Prime, kind: EscalationKind, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pending = [e for e in prime.escalations.pending() if e.kind is kind]
        if pending:
            return pending[0]
        await asyncio.sleep(0.01)
    raise AssertionError(f"no pending {kind.value} escalation within {timeout}s")
