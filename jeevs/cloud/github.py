"""GitHub — the real implementation of the frozen ``GitHubProvider`` contract.

REST API v3 (``api.github.com``), token-authenticated with the documented
headers (``Bearer`` token, ``application/vnd.github+json``, pinned
``X-GitHub-Api-Version``). The client is scoped to one repository — the
same jail discipline as :class:`WorkspaceFilesystem`: a specialist's
GitHub access is the project's repository, not the account.
"""

from __future__ import annotations

import httpx

from jeevs.cloud.rest import RestClient
from jeevs.plugins import ProviderResult

_API_VERSION = "2022-11-28"


class GitHubClient:
    """One repository ("owner/name") through the GitHub REST API."""

    def __init__(self, repository: str, token: str, *,
                 base_url: str = "https://api.github.com",
                 client: httpx.AsyncClient | None = None) -> None:
        if repository.count("/") != 1:
            raise ValueError(f"repository must be 'owner/name', got {repository!r}")
        self._repository = repository
        self._rest = RestClient(base_url, client=client, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": _API_VERSION,
        })

    async def open_pull_request(self, title: str, body: str,
                                head: str, base: str) -> ProviderResult:
        result = await self._rest.call(
            "POST", f"/repos/{self._repository}/pulls",
            action=f"github.open_pull_request {head} -> {base}",
            payload={"title": title, "body": body, "head": head, "base": base},
        )
        if not result.ok:
            return result
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"PR #{result.data.get('number')}: {result.data.get('html_url', '')}",
            output=result.output, data=result.data,
        )

    async def get_checks(self, ref: str) -> ProviderResult:
        result = await self._rest.call(
            "GET", f"/repos/{self._repository}/commits/{ref}/check-runs",
            action=f"github.get_checks {ref}",
        )
        if not result.ok:
            return result
        runs = result.data.get("check_runs", [])
        conclusions = {
            run["name"]: run.get("conclusion") or run.get("status", "")
            for run in runs
        }
        failed = sorted(n for n, c in conclusions.items()
                        if c in ("failure", "timed_out", "cancelled"))
        summary = (f"{len(runs)} check runs"
                   + (f"; failing: {', '.join(failed)}" if failed else "; all passing"
                      if runs else ""))
        return ProviderResult(
            ok=True, action=result.action, summary=summary,
            output=result.output,
            data={"check_runs": conclusions, "failed": failed},
        )

    async def comment(self, target: str, body: str) -> ProviderResult:
        """Comment on an issue or pull request by number (PR comments are

        issue comments in the GitHub API)."""
        result = await self._rest.call(
            "POST", f"/repos/{self._repository}/issues/{target}/comments",
            action=f"github.comment #{target}",
            payload={"body": body},
        )
        if not result.ok:
            return result
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"comment {result.data.get('id')} posted",
            output=result.output, data=result.data,
        )
