"""Integration framework: honest configuration/health, resilient calls.

Adapters must report configuration truthfully (a token/URL/DSN makes them
configured only if the SDK is present), never pretend to connect, and get
retries/timeouts/telemetry from resilient_call composing the hardening guards.
No network is required — the offline-honest paths are what these test.
"""

from __future__ import annotations

import pytest

from jeevs.integrations import (
    CAPABILITIES,
    GitHubIntegration,
    IntegrationConfig,
    IntegrationError,
    PostgresIntegration,
    RedisIntegration,
    SlackIntegration,
    available_integrations,
    resilient_call,
)

# -- honest configuration / health ------------------------------------------

def test_available_integrations_reports_each_adapter_honestly() -> None:
    health = {h.name: h for h in available_integrations()}
    assert set(health) == {"github", "slack", "postgres", "redis"}
    # With no configuration, nothing is configured — reported, not faked.
    assert all(h.configured is False for h in health.values())
    assert all(h.reachable is None for h in health.values())   # not checked offline


def test_github_configured_only_with_a_token() -> None:
    assert GitHubIntegration().configured() is False
    gh = GitHubIntegration(token="ghp_example")
    assert gh.configured() is True                              # httpx is present
    assert gh.health().configured is True
    assert "not checked offline" in gh.health().detail


def test_slack_configured_only_with_a_webhook() -> None:
    assert SlackIntegration().configured() is False
    assert SlackIntegration(webhook_url="https://hooks.slack.com/x").configured()


async def test_unconfigured_calls_raise_actionable_errors() -> None:
    with pytest.raises(IntegrationError, match="not configured"):
        await GitHubIntegration().get_authenticated_user()
    with pytest.raises(IntegrationError, match="not configured"):
        await SlackIntegration().post_message("hi")


def test_database_adapters_are_honest_when_driver_missing() -> None:
    # psycopg / redis are not installed in CI — connecting must raise, not fake.
    with pytest.raises(IntegrationError, match="psycopg not installed"):
        PostgresIntegration(dsn="postgres://localhost/db").connect()
    with pytest.raises(IntegrationError, match="redis not installed"):
        RedisIntegration(url="redis://localhost").client()


def test_every_adapter_advertises_the_capability_vocabulary() -> None:
    assert set(CAPABILITIES) >= {
        "auth", "retries", "health", "timeouts", "telemetry", "streaming",
        "error_recovery",
    }


# -- resilient_call (retries / timeout / telemetry) --------------------------

async def test_resilient_call_retries_then_succeeds() -> None:
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("transient")
        return "ok"

    result = await resilient_call(flaky, config=IntegrationConfig(retries=5))
    assert result == "ok"
    assert calls["n"] == 3


async def test_resilient_call_raises_integration_error_on_timeout() -> None:
    import asyncio

    async def slow() -> None:
        await asyncio.sleep(1)

    with pytest.raises(IntegrationError):
        await resilient_call(
            slow, config=IntegrationConfig(timeout_seconds=0.01, retries=1))


async def test_resilient_call_records_telemetry() -> None:
    from jeevs.autonomy.telemetry import TelemetryCollector
    telemetry = TelemetryCollector()

    async def ok() -> int:
        return 42

    result = await resilient_call(ok, telemetry=telemetry, operation="github.get")
    assert result == 42
    snap = telemetry.snapshot()
    # A latency observation was recorded for the operation.
    assert snap["metrics"]["histograms"]
