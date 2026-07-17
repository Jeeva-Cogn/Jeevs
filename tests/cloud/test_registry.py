"""CloudProviderRegistry: structural validation against the frozen protocols."""

import httpx
import pytest

from jeevs.cloud import (
    AwsCli,
    CloudProviderRegistry,
    CloudRegistrationError,
    GitHubClient,
    NeonClient,
)
from jeevs.plugins import ProviderResult


class NotAGitHub:
    async def open_pull_request(self, title, body, head, base):
        return ProviderResult(True, "x", "y")
    # get_checks and comment are missing — an incomplete implementation.


class FakeTerminal:
    async def run(self, argv, *, timeout_seconds=None):
        return ProviderResult(True, "ran", "exit 0")


def github() -> GitHubClient:
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json={}))
    return GitHubClient("o/r", "t", client=httpx.AsyncClient(transport=transport))


def test_interface_named_providers_are_validated_structurally() -> None:
    registry = CloudProviderRegistry()
    registry.register("github", github())
    registry.register("aws", AwsCli(FakeTerminal()))
    assert registry.names() == ("aws", "github")

    with pytest.raises(CloudRegistrationError, match="lacks 'query'"):
        registry.register("supabase", NotAGitHub())


def test_incomplete_implementation_rejected() -> None:
    registry = CloudProviderRegistry()
    with pytest.raises(CloudRegistrationError) as excinfo:
        registry.register("github", NotAGitHub())
    problems = "\n".join(excinfo.value.problems)
    assert "lacks 'get_checks'" in problems
    assert "lacks 'comment'" in problems


def test_unknown_names_rejected_with_vocabulary() -> None:
    registry = CloudProviderRegistry()
    with pytest.raises(CloudRegistrationError, match="unknown provider name"):
        registry.register("heroku", object())


def test_platform_names_accepted() -> None:
    registry = CloudProviderRegistry()
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json={}))
    registry.register("neon", NeonClient(
        "k", client=httpx.AsyncClient(transport=transport)))
    assert registry.describe()["neon"]["contract"].startswith("platform:")


def test_unavailable_is_honest() -> None:
    registry = CloudProviderRegistry()
    registry.register("aws", AwsCli(FakeTerminal()),
                      available=AwsCli.available())
    described = registry.describe()["aws"]
    assert described["implementation"] == "AwsCli"
    if not described["available"]:
        with pytest.raises(KeyError, match="unavailable"):
            registry.get("aws")


def test_duplicate_rejected() -> None:
    registry = CloudProviderRegistry()
    registry.register("aws", AwsCli(FakeTerminal()))
    with pytest.raises(CloudRegistrationError, match="already registered"):
        registry.register("aws", AwsCli(FakeTerminal()))
