"""Tool framework: contract enforcement, auto-selection, honesty."""

from pathlib import Path

import pytest

from jeevs.events import Event, EventBus
from jeevs.plugins import ProviderResult
from jeevs.tools import (
    KNOWN_ADAPTERS,
    ToolAdapter,
    ToolCall,
    ToolPermissionError,
    ToolRegistry,
    ToolSelectionError,
    ToolUnconfiguredError,
    callable_tool,
    filesystem_tool,
    git_tool,
    shell_tool,
)


def make_tool(*, configured: bool = True, fail_times: int = 0,
              bus: EventBus | None = None) -> tuple[ToolAdapter, dict]:
    state = {"calls": 0}

    async def ping(message: str = "hi") -> ProviderResult:
        state["calls"] += 1
        if state["calls"] <= fail_times:
            return ProviderResult(ok=False, action="ping",
                                  summary=f"scripted failure {state['calls']}")
        return ProviderResult(ok=True, action="ping", summary=message)

    adapter = ToolAdapter(
        "pinger",
        (ToolCall("ping", "net.ping", "net:ping", ping,
                  retryable=True, max_attempts=3, timeout_seconds=5),),
        granted_permissions=frozenset({"net:ping"}),
        auth=lambda: configured,
        bus=bus,
        backoff_base_seconds=0.001,
    )
    return adapter, state


async def test_invoke_logs_health_and_events() -> None:
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe("tool.call", events.append)
    adapter, _ = make_tool(bus=bus)
    result = await adapter.invoke("ping", message="hello")
    assert result.ok and result.summary == "hello"
    assert adapter.health.calls == 1 and adapter.health.failures == 0
    assert events and events[0].payload["tool"] == "pinger"
    assert events[0].payload["ok"] is True


async def test_retry_with_backoff_then_success() -> None:
    adapter, state = make_tool(fail_times=2)
    result = await adapter.invoke("ping")
    assert result.ok and state["calls"] == 3
    assert adapter.health.retries == 2
    assert adapter.health.failures == 2  # the failed attempts are recorded


async def test_retries_exhausted_returns_the_real_failure() -> None:
    adapter, _ = make_tool(fail_times=99)
    result = await adapter.invoke("ping")
    assert not result.ok
    assert "scripted failure 3" in result.summary


async def test_permission_and_configuration_fail_closed() -> None:
    adapter, _ = make_tool()
    adapter._granted = frozenset()  # revoke
    with pytest.raises(ToolPermissionError, match="net:ping"):
        await adapter.invoke("ping")

    unconfigured, state = make_tool(configured=False)
    with pytest.raises(ToolUnconfiguredError, match="not configured"):
        await unconfigured.invoke("ping")
    assert state["calls"] == 0  # never reached the operation


async def test_registry_selects_by_capability_and_health() -> None:
    registry = ToolRegistry()
    good, _ = make_tool()
    flaky, _ = make_tool(fail_times=99)
    flaky.name = "flaky-pinger"
    flaky.health.tool = "flaky-pinger"
    registry.register(good)
    registry.register(flaky)

    # Give both a track record; the flaky one accumulates failures.
    await registry.get("flaky-pinger").invoke("ping")
    await registry.get("pinger").invoke("ping")
    selected = registry.select("net.ping")
    assert selected.name == "pinger"

    with pytest.raises(ToolSelectionError, match="no registered tool"):
        registry.select("net.teleport")

    result = await registry.invoke("net.ping", "ping", message="auto")
    assert result.ok and result.summary == "auto"


async def test_unconfigured_only_capability_is_named() -> None:
    registry = ToolRegistry()
    adapter, _ = make_tool(configured=False)
    registry.register(adapter)
    with pytest.raises(ToolSelectionError, match="unconfigured"):
        registry.select("net.ping")
    # Health reports the truth.
    report = registry.health_report()
    assert report[0]["configured"] is False


async def test_local_adapters_wrap_real_providers(tmp_path: Path) -> None:
    fs = filesystem_tool(tmp_path)
    write = await fs.invoke("write", path="a.txt", content="hello tools")
    assert write.ok
    read = await fs.invoke("read", path="a.txt")
    assert read.ok and "hello tools" in read.output

    sh = shell_tool(tmp_path)
    run = await sh.invoke("run", argv=("python", "-c", "print('shell-ok')"))
    assert run.ok and "shell-ok" in run.output

    git = git_tool(tmp_path)
    assert git.capabilities() == ("vcs.commit", "vcs.inspect")
    status = await git.invoke("status")
    # tmp_path is not a git repository — the result reports that honestly.
    assert not status.ok


async def test_callable_tool_is_the_transport_seam() -> None:
    sent: list[tuple[str, str]] = []

    async def send(to: str, subject: str) -> ProviderResult:
        sent.append((to, subject))
        return ProviderResult(ok=True, action="email.send", summary=subject)

    email = callable_tool(
        "email", {"send": send}, capability="comms.email",
        permission="comms:send", configured=lambda: True,
    )
    result = await email.invoke("send", to="ops@example.com", subject="deploy")
    assert result.ok and sent == [("ops@example.com", "deploy")]


def test_known_adapters_catalog_covers_required_services() -> None:
    services = {r.service for r in KNOWN_ADAPTERS}
    required = {
        "github", "gitlab", "bitbucket", "jira", "linear", "slack",
        "discord", "teams", "docker", "docker-compose", "kubernetes",
        "aws", "azure", "gcp", "terraform", "postgresql", "mysql",
        "supabase", "redis", "browser", "figma", "email", "calendar",
        "filesystem", "shell",
    }
    assert required <= services
    # Every recipe declares its dependency — no adapter pretends to be free.
    assert all(r.requires for r in KNOWN_ADAPTERS)
