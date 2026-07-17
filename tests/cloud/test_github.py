"""GitHubClient: documented wire shapes in, ProviderResults out."""

import httpx
import pytest

from jeevs.cloud import GitHubClient
from tests.providers.conftest import RecordingTransport


def make(handler) -> tuple[GitHubClient, RecordingTransport]:
    recording = RecordingTransport(handler)
    client = GitHubClient("jeeva-dev06/invoice-api", "ghp_test",
                          client=recording.client())
    return client, recording


def test_repository_must_be_owner_slash_name() -> None:
    with pytest.raises(ValueError, match="owner/name"):
        GitHubClient("not-a-repo", "token")


async def test_open_pull_request() -> None:
    client, recording = make(lambda _r: httpx.Response(201, json={
        "number": 41, "html_url": "https://github.com/jeeva-dev06/invoice-api/pull/41",
    }))
    result = await client.open_pull_request(
        "Add pagination", "Keyset pagination for /invoices.",
        head="feature/pagination", base="main",
    )
    assert result.ok is True
    assert "PR #41" in result.summary

    request = recording.requests[-1]
    assert request.url.path == "/repos/jeeva-dev06/invoice-api/pulls"
    assert request.headers["authorization"] == "Bearer ghp_test"
    assert request.headers["x-github-api-version"] == "2022-11-28"
    sent = recording.last_json()
    assert sent == {"title": "Add pagination",
                    "body": "Keyset pagination for /invoices.",
                    "head": "feature/pagination", "base": "main"}


async def test_get_checks_summarizes_failures() -> None:
    client, recording = make(lambda _r: httpx.Response(200, json={
        "total_count": 3,
        "check_runs": [
            {"name": "tests", "status": "completed", "conclusion": "success"},
            {"name": "lint", "status": "completed", "conclusion": "failure"},
            {"name": "build", "status": "in_progress", "conclusion": None},
        ],
    }))
    result = await client.get_checks("abc123")
    assert result.ok is True
    assert result.data["failed"] == ["lint"]
    assert result.data["check_runs"]["build"] == "in_progress"
    assert "failing: lint" in result.summary
    assert recording.requests[-1].url.path.endswith("/commits/abc123/check-runs")


async def test_comment_targets_the_issues_endpoint() -> None:
    client, recording = make(lambda _r: httpx.Response(201, json={"id": 9001}))
    result = await client.comment("41", "CI is green; ready for review.")
    assert result.ok is True and "9001" in result.summary
    assert recording.requests[-1].url.path.endswith("/issues/41/comments")


async def test_failure_is_a_result_not_an_exception() -> None:
    client, _ = make(lambda _r: httpx.Response(422, json={
        "message": "Validation Failed",
    }))
    result = await client.open_pull_request("t", "b", head="h", base="main")
    assert result.ok is False
    assert "HTTP 422" in result.summary
    assert "Validation Failed" in result.output


async def test_transport_failure_is_a_result() -> None:
    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("dns failure")
    client, _ = make(boom)
    result = await client.get_checks("abc123")
    assert result.ok is False
    assert "transport failure" in result.summary
