"""Plugin runtime: registration validation, permissioning, governance,

health tracking, and isolation."""

import pytest

from jeevs.agents import ToolRun
from jeevs.hooks import ALLOW, HookDecision, HookPoint, HookRegistry, HookResult
from jeevs.organization import load_organization
from jeevs.plugins import PluginRegistration, PluginRuntime, PluginRuntimeError
from jeevs.verification import EvidenceKind


class OkPython:
    async def run_tests(self, target: str) -> ToolRun:
        return ToolRun(True, f"pytest {target}", "42 passed",
                       EvidenceKind.TEST_REPORT)

    async def lint(self, target: str) -> ToolRun:
        return ToolRun(True, f"ruff {target}", "clean", EvidenceKind.COMMAND)

    async def typecheck(self, target: str) -> ToolRun:
        return ToolRun(True, f"mypy {target}", "clean", EvidenceKind.COMMAND)


class FaultyGit:
    async def diff_stat(self) -> ToolRun:
        raise RuntimeError("git backend exploded")


@pytest.fixture
def org():
    return load_organization()


@pytest.fixture
def runtime(org) -> PluginRuntime:
    runtime = PluginRuntime(org, HookRegistry())
    runtime.register(PluginRegistration(
        "python-tools", "1.0.0", OkPython(),
        provides=("run_tests", "lint", "typecheck"),
    ))
    return runtime


def test_registration_validation(org, runtime) -> None:
    with pytest.raises(PluginRuntimeError, match="duplicate"):
        runtime.register(PluginRegistration("python-tools", "1.0.1", OkPython()))
    with pytest.raises(PluginRuntimeError, match="not a planned plugin"):
        runtime.register(PluginRegistration("rogue-tools", "1.0.0", OkPython()))
    with pytest.raises(PluginRuntimeError, match="does not declare"):
        runtime.register(PluginRegistration(
            "git-tools", "1.0.0", OkPython(), provides=("run_tests",),
        ))
    with pytest.raises(PluginRuntimeError, match="requires 'docker-tools'"):
        runtime.register(PluginRegistration(
            "ci-tools", "1.0.0", OkPython(), requires=("docker-tools",),
        ))


def test_registries_and_permissions_are_org_truth(org, runtime) -> None:
    assert runtime.version_registry() == {"python-tools": "1.0.0"}
    assert runtime.capability_registry()["python-tools"] == (
        "run_tests", "lint", "typecheck",
    )
    # The permission registry is the org plugin matrix verbatim.
    assert runtime.permission_registry() == org.plugin_matrix()
    problems = runtime.coverage_problems()
    assert "required plugin 'git-tools' is not registered" in problems


async def test_kit_scopes_to_the_specialist_and_governs_calls(org) -> None:
    hooks = HookRegistry()
    blocked: list[str] = []

    def deny_lint(payload):
        if payload.get("method") == "lint":
            blocked.append(payload["actor"])
            return HookResult(HookDecision.BLOCK, reason="lint denied by policy")
        return ALLOW

    hooks.register(HookPoint.PRE_TOOL_USE, deny_lint, owner="test-policy")
    runtime = PluginRuntime(org, hooks)
    runtime.register(PluginRegistration(
        "python-tools", "1.0.0", OkPython(),
        provides=("run_tests", "lint", "typecheck"),
    ))

    kit = runtime.kit_for("python-domain-modeling-engineer")
    spec = org.get("python-domain-modeling-engineer")
    tools = kit.get("python-tools", spec.plugins)

    ok = await tools.run_tests(".")
    assert ok.ok and runtime.health.get("python-tools").calls == 1

    denied = await tools.lint(".")
    assert not denied.ok and "blocked by test-policy" in denied.summary
    assert blocked == ["specialist:python-domain-modeling-engineer"]
    health = runtime.health.get("python-tools")
    assert health.failures == 1 and "governance blocked" in health.last_error

    # The kit contains only the specialist's allowed plugins.
    assert not kit.provides("docker-tools")


async def test_plugin_faults_are_contained_and_tracked(org) -> None:
    runtime = PluginRuntime(org, HookRegistry())
    runtime.register(PluginRegistration(
        "git-tools", "1.0.0", FaultyGit(), provides=("diff_stat",),
    ))
    kit = runtime.kit_for("python-domain-modeling-engineer")
    spec = org.get("python-domain-modeling-engineer")
    git = kit.get("git-tools", spec.plugins)

    run = await git.diff_stat()
    assert not run.ok and "plugin fault: git backend exploded" in run.summary
    health = runtime.health.get("git-tools")
    assert health.failures == 1 and health.reliability in ("unreliable", "degraded")


def test_health_snapshot_shape(runtime) -> None:
    snapshot = runtime.health.snapshot()
    entry = snapshot["python-tools"]
    assert entry["version"] == "1.0.0"
    assert entry["reliability"] == "unproven"
    assert set(entry) >= {"calls", "failures", "retries", "success_rate",
                          "mean_latency_ms", "max_latency_ms", "available"}
