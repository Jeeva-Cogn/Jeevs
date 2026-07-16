"""Fakes for specialist testing: capabilities that record and succeed (or

fail on script), and a deterministic cognition provider."""

from __future__ import annotations

from typing import Any

import pytest

from jeevs.agents import (
    CAPABILITY_INTERFACES,
    CapabilityKit,
    CognitionRequest,
    CognitionResponse,
    ToolRun,
)
from jeevs.organization import load_organization
from jeevs.skills import load_library
from jeevs.verification import EvidenceKind

# Evidence kind each fake method reports — mirrors what real providers emit.
_METHOD_KINDS: dict[str, EvidenceKind] = {
    "run_tests": EvidenceKind.TEST_REPORT,
    "test": EvidenceKind.TEST_REPORT,
    "run_eval": EvidenceKind.TEST_REPORT,
    "measure_retrieval": EvidenceKind.TEST_REPORT,
    "probe": EvidenceKind.HTTP,
    "verify_artifact": EvidenceKind.HTTP,
    "gradle": EvidenceKind.BUILD,
    "verify_signing": EvidenceKind.BUILD,
    "build": EvidenceKind.COMMAND,
    "build_image": EvidenceKind.BUILD,
    "run_container": EvidenceKind.BUILD,
}


class FakeCapability:
    """Answers any interface method with a scripted ToolRun and records it."""

    def __init__(self, plugin_id: str, log: list[tuple[str, str]],
                 failures: set[str]) -> None:
        self._plugin_id = plugin_id
        self._log = log
        self._failures = failures

    def __getattr__(self, method: str):
        async def call(*args: Any, **kwargs: Any) -> ToolRun:
            self._log.append((self._plugin_id, method))
            key = f"{self._plugin_id}.{method}"
            ok = key not in self._failures
            return ToolRun(
                ok=ok,
                command=f"{key}({', '.join(map(repr, args))})",
                summary=f"{key}: {'ok' if ok else 'scripted failure'}",
                evidence_kind=_METHOD_KINDS.get(method, EvidenceKind.COMMAND),
                output=f"captured output of {key}",
                data={"p95": 210, "p99": 480} if method == "run_load" else {},
            )

        return call


class FakeCognition:
    """Deterministic generation: structured-looking output per purpose,

    JSON where a probe plan is requested, with scripted usage."""

    def __init__(self, tokens_per_call: tuple[int, int] = (900, 400)) -> None:
        self.calls: list[CognitionRequest] = []
        self.tokens_per_call = tokens_per_call

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        self.calls.append(request)
        if "probe" in request.purpose or "denial" in request.purpose:
            content = ('[{"method": "GET", "path": "/api/v1/resource", '
                       '"expected_status": 200}]')
        else:
            content = (
                f"# generated: {request.purpose}\n"
                f"work order: {request.work_order[:80]}\n"
                f"method skills: {request.method.count('# Skill:')}\n"
                "mitigation: recorded per finding\n"
            )
        input_tokens, output_tokens = self.tokens_per_call
        return CognitionResponse(
            content=content, input_tokens=input_tokens, output_tokens=output_tokens,
            notes="fake-cognition",
        )


@pytest.fixture(scope="module")
def org():
    return load_organization()


@pytest.fixture(scope="module")
def library():
    return load_library()


@pytest.fixture
def capability_log() -> list[tuple[str, str]]:
    return []


@pytest.fixture
def kit(capability_log) -> CapabilityKit:
    return make_kit(capability_log)


def make_kit(log: list[tuple[str, str]], failures: set[str] | None = None) -> CapabilityKit:
    failures = failures or set()
    return CapabilityKit({
        plugin_id: FakeCapability(plugin_id, log, failures)
        for plugin_id in CAPABILITY_INTERFACES
    })


@pytest.fixture
def cognition() -> FakeCognition:
    return FakeCognition()
