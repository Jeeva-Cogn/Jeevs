"""Capability interfaces — the plugin contracts specialists depend on.

Specialists never touch GitHub, Docker, databases, filesystems, or browsers
directly: every side effect flows through one of these interfaces, injected
at construction. The interface ids match the organization's planned plugin
ids exactly (``jeevs.organization.PLANNED_PLUGINS``), so the org's plugin
matrix *is* the permission table. Phase 3C's plugin runtime supplies
governed, health-instrumented implementations; tests supply fakes.

Every method returns a :class:`ToolRun` — the uniform observation record
that becomes verification evidence. A capability call that cannot run
returns ``ok=False`` with the reason; it never fabricates success.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from jeevs.verification import EvidenceKind


@dataclass(frozen=True, slots=True)
class ToolRun:
    """One capability invocation's observed outcome."""

    ok: bool
    command: str                 # what was actually executed/requested
    summary: str                 # the load-bearing detail (counts, codes)
    evidence_kind: EvidenceKind
    output: str = ""             # captured output (bounded by the provider)
    data: dict[str, Any] = field(default_factory=dict)


class CapabilityError(RuntimeError):
    """A capability was requested that this specialist may not use, or the

    injected kit does not provide."""


# --- the fifteen planned-plugin interfaces ----------------------------------


class GitTools(Protocol):
    async def stage_files(self, files: Mapping[str, str]) -> ToolRun: ...
    async def commit(self, message: str) -> ToolRun: ...
    async def diff_stat(self) -> ToolRun: ...


class PythonTools(Protocol):
    async def run_tests(self, target: str) -> ToolRun: ...
    async def lint(self, target: str) -> ToolRun: ...
    async def typecheck(self, target: str) -> ToolRun: ...


class FastapiTools(Protocol):
    async def validate_openapi(self, document: str) -> ToolRun: ...
    async def probe(self, method: str, path: str, expected_status: int) -> ToolRun: ...


class PostgresTools(Protocol):
    async def explain(self, query: str) -> ToolRun: ...
    async def execute(self, sql: str) -> ToolRun: ...
    async def run_alembic(self, command: str) -> ToolRun: ...


class FlutterTools(Protocol):
    async def analyze(self) -> ToolRun: ...
    async def test(self) -> ToolRun: ...
    async def build(self, target: str) -> ToolRun: ...


class AndroidTools(Protocol):
    async def gradle(self, task: str) -> ToolRun: ...
    async def verify_signing(self, artifact: str) -> ToolRun: ...


class WebTools(Protocol):
    async def build(self) -> ToolRun: ...
    async def test(self) -> ToolRun: ...
    async def accessibility_scan(self, target: str) -> ToolRun: ...


class DockerTools(Protocol):
    async def build_image(self, tag: str, context: str) -> ToolRun: ...
    async def run_container(self, image: str, command: str) -> ToolRun: ...


class CiTools(Protocol):
    async def validate_config(self, config: str) -> ToolRun: ...


class ReleaseTools(Protocol):
    async def tag(self, version: str, message: str) -> ToolRun: ...
    async def verify_artifact(self, reference: str) -> ToolRun: ...


class ObservabilityTools(Protocol):
    async def capture_telemetry(self, exercise_command: str) -> ToolRun: ...


class SecurityTools(Protocol):
    async def audit_dependencies(self, target: str) -> ToolRun: ...
    async def scan_secrets(self, target: str) -> ToolRun: ...


class AiTools(Protocol):
    async def run_eval(self, eval_set: str, template: str) -> ToolRun: ...
    async def measure_retrieval(self, labeled_set: str) -> ToolRun: ...


class LoadTestTools(Protocol):
    async def run_load(self, profile: str) -> ToolRun: ...


class DocsTools(Protocol):
    async def check_links(self, target: str) -> ToolRun: ...
    async def run_examples(self, target: str) -> ToolRun: ...


# Interface classes by planned-plugin id; the factory validates coverage.
CAPABILITY_INTERFACES: dict[str, type] = {
    "git-tools": GitTools,
    "python-tools": PythonTools,
    "fastapi-tools": FastapiTools,
    "postgres-tools": PostgresTools,
    "flutter-tools": FlutterTools,
    "android-tools": AndroidTools,
    "web-tools": WebTools,
    "docker-tools": DockerTools,
    "ci-tools": CiTools,
    "release-tools": ReleaseTools,
    "observability-tools": ObservabilityTools,
    "security-tools": SecurityTools,
    "ai-tools": AiTools,
    "load-test-tools": LoadTestTools,
    "docs-tools": DocsTools,
}


class CapabilityKit:
    """The injected capability set for one specialist.

    Holds implementations keyed by plugin id; access is checked against the
    specialist's allowed plugins at :meth:`get` — permission enforcement at
    the seam, in addition to whatever the runtime enforces upstream."""

    def __init__(self, implementations: Mapping[str, object]) -> None:
        unknown = set(implementations) - set(CAPABILITY_INTERFACES)
        if unknown:
            raise CapabilityError(f"unknown capability ids: {sorted(unknown)}")
        self._implementations = dict(implementations)

    def provides(self, plugin_id: str) -> bool:
        return plugin_id in self._implementations

    def get(self, plugin_id: str, allowed: tuple[str, ...]) -> Any:
        if plugin_id not in allowed:
            raise CapabilityError(
                f"capability {plugin_id!r} is not in this specialist's allowed "
                f"plugins {sorted(allowed)}"
            )
        try:
            return self._implementations[plugin_id]
        except KeyError:
            raise CapabilityError(
                f"capability {plugin_id!r} is allowed but not provided by the "
                "injected kit"
            ) from None
