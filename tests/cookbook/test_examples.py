"""Every documented example must execute successfully in CI.

This is the guarantee behind the cookbook: if any example stops working, CI
goes red here. Each example's ``main`` is imported and run, and its result
dict is checked for the outcome the docs promise.
"""

from __future__ import annotations

import importlib

import pytest

from examples import EXAMPLES, run


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_runs_and_returns_a_result(name: str) -> None:
    module = importlib.import_module(f"examples.{name}")
    assert hasattr(module, "main"), f"examples.{name} must expose main()"
    result = run(module.main)
    assert isinstance(result, dict) and result, f"{name} returned nothing"


def test_quickstart_boots_the_platform() -> None:
    from examples import quickstart

    result = run(quickstart.main)
    assert result["started"] is True
    assert result["specialists"] == 35


def test_distributed_queue_processes_all_tasks() -> None:
    from examples import distributed_queue

    result = run(distributed_queue.main)
    assert result["processed"] == 5
    assert result["succeeded"] == 5


def test_workflow_compiles_loops_and_approvals() -> None:
    from examples import workflow_definition

    result = run(workflow_definition.main)
    # for_each over two targets → two build tasks + one release task.
    assert result["tasks"] == ["build-0", "build-1", "release"]
    assert result["approvals"] == ["release"]
    assert result["requires_checkpoint"] is True


def test_security_example_authenticates_and_authorizes() -> None:
    from examples import security_signed_request

    result = run(security_signed_request.main)
    assert result["authenticated"] is True
    assert result["authorized"] is True


def test_artifact_example_verifies_integrity_and_signature() -> None:
    from examples import artifact_provenance

    result = run(artifact_provenance.main)
    assert result["integrity_ok"] is True
    assert result["signature_ok"] is True


def test_plugin_example_rejects_unknown_keys() -> None:
    from examples import plugin_manifest

    result = run(plugin_manifest.main)
    assert result["rejects_unknown_keys"] is True
    assert "metrics" in result["capabilities"]


def test_doctor_reports_healthy_environment() -> None:
    from examples import doctor

    report = doctor.diagnose()
    assert report["healthy"] is True
    names = {c["check"] for c in report["checks"]}
    assert {"python-version", "core-import", "state-writable"} <= names
    rendered = doctor.render(report)
    assert "jeevs doctor" in rendered
