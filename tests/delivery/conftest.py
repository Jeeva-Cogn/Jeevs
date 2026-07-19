"""Delivery-layer fixtures: a real Prime over the real organization plan,
with stub specialists and a scripted cognition provider at the two seams
where model-backed behavior plugs in (exactly the existing test approach).

``DeliveryStubExecutor`` mimics the specialist output contract faithfully:
artifacts under ``result``, claims, and usage. It claims the delivery's
acceptance criteria only on the final ``assurance-review`` step so the
orchestrator's early-stop cannot skip unstarted work, and it claims the
fix criterion on ``fix-*`` steps so fix directives can verify.
"""

from __future__ import annotations

from typing import Any

import pytest

from jeevs.config import JeevsConfig
from jeevs.delivery import (
    ConventionArchitect,
    DeliveryDirector,
    DeliveryPlanner,
    DocumentationPresenceRunner,
    ProgressReporter,
    PythonSyntaxLintRunner,
    ReviewBoard,
    StaticSecurityScanRunner,
    StructuredRequirementsAnalyst,
)
from jeevs.organization import load_organization
from jeevs.prime import Prime, PrimeServices
from jeevs.quality import QualityGate
from jeevs.routing import TaskClass
from tests.conftest import LedgerVerifier, RequireEvidenceCriterion

CRITERIA = (
    "todo items can be created, listed, and completed",
    "completed items are excluded from the active list",
)

CLEAN_MODULE = (
    '"""Todo domain module."""\n\n'
    "def add_item(items: list, title: str) -> dict:\n"
    '    item = {"title": title, "done": False}\n'
    "    items.append(item)\n"
    "    return item\n"
)

README = (
    "# todo-app\n\nA small todo application produced by the delivery "
    "pipeline test stack. It supports creating, listing, and completing "
    "todo items, keeps completed items out of the active list, and ships "
    "with tests, documentation, and a deployment guide.\n"
)


def delivery_scripts(*, insecure_first: bool = False) -> dict[str, dict[str, str]]:
    """Artifacts per step id. ``insecure_first`` plants a finding the
    static security scan will catch, for fix-loop tests."""
    domain = CLEAN_MODULE
    if insecure_first:
        domain += 'password = "super-secret-value"\n'
    return {
        "module-domain": {"todo_app/domain.py": domain},
        "module-storage": {"todo_app/storage.py": (
            '"""Storage layer."""\n\nSTORE: dict = {}\n'
        )},
        "module-api": {"todo_app/api.py": (
            '"""API layer."""\n\nROUTES = ["/health", "/items"]\n'
        )},
        "module-web": {"todo_app/web/index.html": "<!doctype html><title>todo</title>"},
        "assurance-tests": {"tests/test_todo.py": (
            "from todo_app.domain import add_item\n\n"
            "def test_add_item():\n"
            "    items = []\n"
            "    assert add_item(items, 'x')['done'] is False\n"
        )},
        "assurance-docs": {"README.md": README},
        "assurance-security": {"threat-model.md": "# Threat model\n\nNo findings.\n"},
        "assurance-review": {"review-notes.md": "# Review\n\nApproved.\n"},
        # The fix for the planted security finding rewrites the module clean.
        "fix-security": {"todo_app/domain.py": CLEAN_MODULE},
    }


class DeliveryStubExecutor:
    """Specialist stub honoring the output contract of SpecialistExecutor."""

    def __init__(
        self,
        scripts: dict[str, dict[str, str]],
        criteria: tuple[str, ...] = CRITERIA,
        fail_times: dict[str, int] | None = None,
    ) -> None:
        self.scripts = scripts
        self.criteria = criteria
        self.fail_times = dict(fail_times or {})
        self.calls: dict[str, int] = {}

    async def execute(self, run: Any, step: Any) -> dict[str, Any]:
        step_id = step.spec.step_id
        self.calls[step_id] = self.calls.get(step_id, 0) + 1
        if self.calls[step_id] <= self.fail_times.get(step_id, 0):
            raise RuntimeError(f"scripted failure #{self.calls[step_id]}")
        claims = [f"claim {step_id}"]
        if step_id == "assurance-review":
            claims.extend(self.criteria)
        if step_id.startswith("fix-"):
            claims.append(
                f"the {step_id.removeprefix('fix-')} review failure is addressed"
            )
        return {
            "result": dict(self.scripts.get(step_id, {})),
            "claims": claims,
            "usage": {"input_tokens": 200, "output_tokens": 100},
        }


def delivery_config() -> JeevsConfig:
    return JeevsConfig.model_validate({
        "tokens": {"session_budget": 8_000_000, "task_budget": 1_500_000},
        "prime": {"auto_approve_token_ceiling": 1_000_000},
        "workflow": {"max_step_retries": 1, "step_timeout_seconds": 10},
    })


async def make_prime(executor: DeliveryStubExecutor) -> tuple[Prime, PrimeServices]:
    services = PrimeServices.standard(delivery_config())
    services.verifiers.register(LedgerVerifier())
    services.gates.register(
        QualityGate("code-change", [RequireEvidenceCriterion()])
    )
    services.gates.register(QualityGate("document", [RequireEvidenceCriterion()]))
    prime = Prime(services)
    prime.specialists.register(
        "stub-generators",
        (TaskClass.CODE_GENERATION, TaskClass.DEEP_REASONING, TaskClass.CODE_REVIEW),
        lambda: executor,
    )
    await prime.start()
    return prime, services


def make_director(
    prime: Prime,
    services: PrimeServices,
    workspace_root: Any,
    *,
    progress: ProgressReporter | None = None,
    max_fix_rounds: int = 2,
) -> DeliveryDirector:
    return DeliveryDirector(
        prime=prime,
        services=services,
        planner=DeliveryPlanner(load_organization()),
        analyst=StructuredRequirementsAnalyst(),
        architect=ConventionArchitect(),
        board=ReviewBoard((
            PythonSyntaxLintRunner(),
            StaticSecurityScanRunner(),
            DocumentationPresenceRunner(),
        )),
        workspace_root=workspace_root,
        progress=progress,
        max_fix_rounds=max_fix_rounds,
    )


@pytest.fixture
def scripts() -> dict[str, dict[str, str]]:
    return delivery_scripts()
