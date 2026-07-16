"""Provider interfaces — the backend contracts the plugin runtime hosts.

A *provider* is a low-level backend (Git, Docker, PostgreSQL, GitHub, …);
a *plugin* (the organization's fifteen capability bundles) is implemented
in terms of providers. Everything is dependency-injected: specialists see
capability interfaces, capabilities see providers, and nothing constructs
its own backend access.

Honesty rule for implementations: a provider is *real* only where it can be
locally verified (filesystem, terminal, git, python toolchain, docker CLI,
artifact store). Cloud and remote backends (GitHub, Supabase, Firebase,
AWS, Azure, Google Cloud, MCP, Claude Code, browser) are contracts with
test fakes until credentials and environments exist — a protocol is a
deliverable; untestable "real" code is not.

All results use :class:`ProviderResult`; failures are results, not
exceptions, so health tracking sees every outcome.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class ProviderResult:
    ok: bool
    action: str                 # what was performed, replayably
    summary: str                # load-bearing detail: codes, counts, ids
    output: str = ""            # bounded captured output
    data: dict[str, Any] = field(default_factory=dict)


class FilesystemProvider(Protocol):
    """Workspace-jailed file access; paths outside the root are errors."""

    async def read(self, path: str) -> ProviderResult: ...
    async def write(self, path: str, content: str) -> ProviderResult: ...
    async def listdir(self, path: str) -> ProviderResult: ...


class TerminalProvider(Protocol):
    """Governed subprocess execution: argument vectors only (SEC-5), an

    explicit timeout, bounded output, workspace cwd."""

    async def run(self, argv: tuple[str, ...], *,
                  timeout_seconds: float | None = None) -> ProviderResult: ...


class GitProvider(Protocol):
    async def status(self) -> ProviderResult: ...
    async def stage(self, paths: tuple[str, ...]) -> ProviderResult: ...
    async def commit(self, message: str) -> ProviderResult: ...
    async def diff_stat(self) -> ProviderResult: ...


class GitHubProvider(Protocol):
    async def open_pull_request(self, title: str, body: str,
                                head: str, base: str) -> ProviderResult: ...
    async def get_checks(self, ref: str) -> ProviderResult: ...
    async def comment(self, target: str, body: str) -> ProviderResult: ...


class PythonToolchainProvider(Protocol):
    async def pytest(self, target: str) -> ProviderResult: ...
    async def ruff(self, target: str) -> ProviderResult: ...
    async def mypy(self, target: str) -> ProviderResult: ...


class DockerProvider(Protocol):
    async def build(self, tag: str, context: str) -> ProviderResult: ...
    async def run(self, image: str, argv: tuple[str, ...]) -> ProviderResult: ...


class BrowserProvider(Protocol):
    async def navigate(self, url: str) -> ProviderResult: ...
    async def snapshot(self) -> ProviderResult: ...


class FastapiProbeProvider(Protocol):
    async def probe(self, method: str, url: str,
                    expected_status: int) -> ProviderResult: ...
    async def validate_openapi(self, document: str) -> ProviderResult: ...


class FlutterToolchainProvider(Protocol):
    async def analyze(self) -> ProviderResult: ...
    async def test(self) -> ProviderResult: ...
    async def build(self, target: str) -> ProviderResult: ...


class AndroidToolchainProvider(Protocol):
    async def gradle(self, task: str) -> ProviderResult: ...
    async def apksigner_verify(self, artifact: str) -> ProviderResult: ...


class PostgresProvider(Protocol):
    async def execute(self, sql: str) -> ProviderResult: ...
    async def explain(self, query: str) -> ProviderResult: ...
    async def alembic(self, command: str) -> ProviderResult: ...


class SupabaseProvider(Protocol):
    async def query(self, table: str, params: Mapping[str, str]) -> ProviderResult: ...
    async def rpc(self, function: str, payload: Mapping[str, Any]) -> ProviderResult: ...


class FirebaseProvider(Protocol):
    async def deploy(self, target: str) -> ProviderResult: ...
    async def get_document(self, path: str) -> ProviderResult: ...


class AwsProvider(Protocol):
    async def invoke(self, service: str, operation: str,
                     params: Mapping[str, Any]) -> ProviderResult: ...


class AzureProvider(Protocol):
    async def invoke(self, service: str, operation: str,
                     params: Mapping[str, Any]) -> ProviderResult: ...


class GoogleCloudProvider(Protocol):
    async def invoke(self, service: str, operation: str,
                     params: Mapping[str, Any]) -> ProviderResult: ...


class McpProvider(Protocol):
    async def list_tools(self, server: str) -> ProviderResult: ...
    async def call_tool(self, server: str, tool: str,
                        arguments: Mapping[str, Any]) -> ProviderResult: ...


class ClaudeCodeProvider(Protocol):
    """The cognition backend: delegates a bounded generation task."""

    async def generate(self, purpose: str, instructions: str,
                       payload: Mapping[str, Any],
                       max_output_tokens: int) -> ProviderResult: ...


class ArtifactStoreProvider(Protocol):
    async def put(self, name: str, content: str) -> ProviderResult: ...
    async def get(self, name: str) -> ProviderResult: ...
    async def list_artifacts(self, prefix: str) -> ProviderResult: ...


class CiProvider(Protocol):
    async def validate_config(self, config: str) -> ProviderResult: ...
    async def dispatch(self, workflow: str, ref: str) -> ProviderResult: ...


PROVIDER_INTERFACES: dict[str, type] = {
    "filesystem": FilesystemProvider,
    "terminal": TerminalProvider,
    "git": GitProvider,
    "github": GitHubProvider,
    "python": PythonToolchainProvider,
    "docker": DockerProvider,
    "browser": BrowserProvider,
    "fastapi": FastapiProbeProvider,
    "flutter": FlutterToolchainProvider,
    "android": AndroidToolchainProvider,
    "postgresql": PostgresProvider,
    "supabase": SupabaseProvider,
    "firebase": FirebaseProvider,
    "aws": AwsProvider,
    "azure": AzureProvider,
    "google-cloud": GoogleCloudProvider,
    "mcp": McpProvider,
    "claude-code": ClaudeCodeProvider,
    "artifact-store": ArtifactStoreProvider,
    "ci": CiProvider,
}
