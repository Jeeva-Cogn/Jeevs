"""Tool adapters — existing providers and clients behind the tool contract.

Nothing here reimplements an integration. Local adapters wrap the plugin
runtime's real providers (:class:`~jeevs.plugins.WorkspaceFilesystem`,
:class:`~jeevs.plugins.LocalTerminal`, :class:`~jeevs.plugins.LocalGit`,
:class:`~jeevs.plugins.DockerCli`, :class:`~jeevs.plugins.PythonToolchain`);
service adapters wrap the cloud layer's real clients (GitHub, Supabase,
the AWS/Azure/GCloud CLIs, generic REST). :func:`callable_tool` turns any
injected async callable set into a tool, which is how mail/calendar/chat
transports plug in without Jeevs shipping fabricated SaaS clients.

:data:`KNOWN_ADAPTERS` is the declared integration catalog: every service
the platform supports, each naming the capability it provides, the
permissions it needs, and the dependency that must be injected to make it
live. A recipe without its dependency is honest inventory, not a working
tool — the registry will report such adapters unconfigured.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jeevs.events import EventBus
from jeevs.plugins import (
    DockerCli,
    LocalGit,
    LocalTerminal,
    ProviderResult,
    PythonToolchain,
    WorkspaceFilesystem,
)
from jeevs.tools.framework import AuthState, ToolAdapter, ToolCall


def filesystem_tool(root: Path, *, bus: EventBus | None = None) -> ToolAdapter:
    """Workspace-jailed filesystem access as a tool."""
    fs = WorkspaceFilesystem(Path(root))
    return ToolAdapter(
        "filesystem",
        (
            ToolCall("read", "fs.read", "fs:read", fs.read,
                     timeout_seconds=10),
            ToolCall("write", "fs.write", "fs:write", fs.write,
                     timeout_seconds=10),
            ToolCall("listdir", "fs.read", "fs:read", fs.listdir,
                     timeout_seconds=10),
        ),
        granted_permissions=frozenset({"fs:read", "fs:write"}),
        bus=bus,
        description=f"workspace filesystem rooted at {root}",
    )


def shell_tool(workdir: Path, *, bus: EventBus | None = None,
               timeout_seconds: float = 120.0) -> ToolAdapter:
    """The local terminal as a tool (commands run in ``workdir``)."""
    terminal = LocalTerminal(Path(workdir), default_timeout_seconds=timeout_seconds)
    return ToolAdapter(
        "shell",
        (
            ToolCall("run", "shell.run", "shell:execute", terminal.run,
                     timeout_seconds=timeout_seconds + 5),
        ),
        granted_permissions=frozenset({"shell:execute"}),
        bus=bus,
        description=f"local shell in {workdir}",
    )


def git_tool(workdir: Path, *, bus: EventBus | None = None) -> ToolAdapter:
    terminal = LocalTerminal(Path(workdir))
    git = LocalGit(terminal)
    return ToolAdapter(
        "git",
        (
            ToolCall("status", "vcs.inspect", "vcs:read", git.status,
                     timeout_seconds=30),
            ToolCall("diff_stat", "vcs.inspect", "vcs:read", git.diff_stat,
                     timeout_seconds=30),
            ToolCall("stage", "vcs.commit", "vcs:write", git.stage,
                     timeout_seconds=30),
            ToolCall("commit", "vcs.commit", "vcs:write", git.commit,
                     timeout_seconds=30),
        ),
        granted_permissions=frozenset({"vcs:read", "vcs:write"}),
        bus=bus,
        description=f"git in {workdir}",
    )


def python_toolchain_tool(workdir: Path, *,
                          bus: EventBus | None = None) -> ToolAdapter:
    terminal = LocalTerminal(Path(workdir))
    toolchain = PythonToolchain(terminal)
    return ToolAdapter(
        "python-toolchain",
        (
            ToolCall("pytest", "quality.tests", "shell:execute",
                     toolchain.pytest, timeout_seconds=600),
            ToolCall("ruff", "quality.lint", "shell:execute",
                     toolchain.ruff, timeout_seconds=120),
            ToolCall("mypy", "quality.types", "shell:execute",
                     toolchain.mypy, timeout_seconds=300),
        ),
        granted_permissions=frozenset({"shell:execute"}),
        bus=bus,
        description=f"pytest/ruff/mypy in {workdir}",
    )


def docker_tool(workdir: Path, *, bus: EventBus | None = None) -> ToolAdapter:
    terminal = LocalTerminal(Path(workdir))
    docker = DockerCli(terminal)
    return ToolAdapter(
        "docker",
        (
            ToolCall("build", "container.build", "container:build",
                     docker.build, timeout_seconds=600),
            ToolCall("run", "container.run", "container:run",
                     docker.run, timeout_seconds=600),
        ),
        granted_permissions=frozenset({"container:build", "container:run"}),
        auth=DockerCli.available,   # unconfigured when the CLI is absent
        bus=bus,
        description="docker CLI",
    )


def cloud_tool(
    name: str,
    client: Any,
    operations: tuple[tuple[str, str, str, str], ...],
    *,
    configured: AuthState,
    bus: EventBus | None = None,
    granted: frozenset[str] | None = None,
    timeout_seconds: float = 60.0,
) -> ToolAdapter:
    """Wrap a :mod:`jeevs.cloud` client. ``operations`` rows are
    ``(operation, client_method, capability, permission)``; ``configured``
    reports whether real credentials/transport are present."""
    calls = tuple(
        ToolCall(op, capability, permission, getattr(client, method),
                 retryable=True, max_attempts=3,
                 timeout_seconds=timeout_seconds)
        for op, method, capability, permission in operations
    )
    permissions = granted
    if permissions is None:
        permissions = frozenset(c.permission for c in calls)
    return ToolAdapter(
        name, calls, granted_permissions=permissions,
        auth=configured, bus=bus,
        description=f"cloud client {type(client).__name__}",
    )


def callable_tool(
    name: str,
    operations: dict[str, Callable[..., Awaitable[ProviderResult]]],
    *,
    capability: str,
    permission: str,
    configured: AuthState | None = None,
    bus: EventBus | None = None,
    timeout_seconds: float = 60.0,
    description: str = "",
) -> ToolAdapter:
    """Any injected async callable set as a tool — the seam through which
    mail, calendar, chat, and issue-tracker transports integrate without
    Jeevs fabricating their clients."""
    calls = tuple(
        ToolCall(op_name, capability, permission, handler,
                 retryable=True, max_attempts=2,
                 timeout_seconds=timeout_seconds)
        for op_name, handler in sorted(operations.items())
    )
    return ToolAdapter(
        name, calls, granted_permissions=frozenset({permission}),
        auth=configured, bus=bus, description=description,
    )


@dataclass(frozen=True, slots=True)
class AdapterRecipe:
    """Declared integration: what it provides and what makes it live."""

    service: str
    capability: str
    permissions: tuple[str, ...]
    requires: str               # the dependency that must be injected
    via: str                    # which constructor/client realizes it


KNOWN_ADAPTERS: tuple[AdapterRecipe, ...] = (
    AdapterRecipe("github", "vcs.hosting", ("vcs:read", "vcs:write"),
                  "repository + token", "cloud_tool(jeevs.cloud.GitHubClient)"),
    AdapterRecipe("gitlab", "vcs.hosting", ("vcs:read", "vcs:write"),
                  "base_url + token", "cloud_tool(jeevs.cloud.RestClient)"),
    AdapterRecipe("bitbucket", "vcs.hosting", ("vcs:read", "vcs:write"),
                  "base_url + token", "cloud_tool(jeevs.cloud.RestClient)"),
    AdapterRecipe("jira", "issues.tracking", ("issues:read", "issues:write"),
                  "base_url + token", "cloud_tool(jeevs.cloud.RestClient)"),
    AdapterRecipe("linear", "issues.tracking", ("issues:read", "issues:write"),
                  "api key", "cloud_tool(jeevs.cloud.RestClient)"),
    AdapterRecipe("slack", "chat.messaging", ("chat:write",),
                  "webhook/token transport", "callable_tool"),
    AdapterRecipe("discord", "chat.messaging", ("chat:write",),
                  "webhook transport", "callable_tool"),
    AdapterRecipe("teams", "chat.messaging", ("chat:write",),
                  "webhook transport", "callable_tool"),
    AdapterRecipe("docker", "container.build", ("container:build",
                  "container:run"), "docker CLI on PATH", "docker_tool"),
    AdapterRecipe("docker-compose", "container.orchestrate",
                  ("container:run",), "docker CLI on PATH", "shell_tool"),
    AdapterRecipe("kubernetes", "container.orchestrate",
                  ("cluster:admin",), "kubectl + kubeconfig", "callable_tool"),
    AdapterRecipe("aws", "cloud.provision", ("cloud:admin",),
                  "aws CLI + credentials", "cloud_tool(jeevs.cloud.AwsCli)"),
    AdapterRecipe("azure", "cloud.provision", ("cloud:admin",),
                  "az CLI + credentials", "cloud_tool(jeevs.cloud.AzureCli)"),
    AdapterRecipe("gcp", "cloud.provision", ("cloud:admin",),
                  "gcloud CLI + credentials",
                  "cloud_tool(jeevs.cloud.GcloudCli)"),
    AdapterRecipe("terraform", "infra.as_code", ("cloud:admin",),
                  "terraform CLI", "shell_tool"),
    AdapterRecipe("postgresql", "db.sql", ("db:read", "db:write"),
                  "psql/driver + DSN", "callable_tool"),
    AdapterRecipe("mysql", "db.sql", ("db:read", "db:write"),
                  "mysql client + DSN", "callable_tool"),
    AdapterRecipe("supabase", "db.hosted", ("db:read", "db:write"),
                  "project url + key", "cloud_tool(jeevs.cloud.SupabaseClient)"),
    AdapterRecipe("redis", "db.cache", ("db:read", "db:write"),
                  "redis client + DSN", "callable_tool"),
    AdapterRecipe("browser", "browser.automation", ("browser:drive",),
                  "driver (local HTML built-in; Playwright optional)",
                  "browser_tool"),
    AdapterRecipe("figma", "design.files", ("design:read",),
                  "api token", "cloud_tool(jeevs.cloud.RestClient)"),
    AdapterRecipe("email", "comms.email", ("comms:send",),
                  "SMTP/API transport", "callable_tool"),
    AdapterRecipe("calendar", "comms.calendar", ("comms:read", "comms:write"),
                  "calendar API transport", "callable_tool"),
    AdapterRecipe("filesystem", "fs.read", ("fs:read", "fs:write"),
                  "workspace root", "filesystem_tool"),
    AdapterRecipe("shell", "shell.run", ("shell:execute",),
                  "working directory", "shell_tool"),
)
