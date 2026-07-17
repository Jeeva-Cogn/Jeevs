"""Deployment platforms — Cloudflare, Railway, Render, Vercel, Netlify, Neon.

These are Phase 4 additions beyond the frozen twenty provider interfaces:
each client exposes the platform's *documented* operations and nothing
else. The honesty rule is method-level here — an endpoint appears only
when its path, verb, and auth scheme are documented platform API facts:

- **Cloudflare**: API v4 (``api.cloudflare.com/client/v4``), bearer token;
  token verification, zone listing, cache purge.
- **Railway**: a GraphQL API (``backboard.railway.app/graphql/v2``); the
  client is a generic authenticated ``graphql(query, variables)`` — the
  schema belongs to the caller, and hard-coding guessed queries would be
  fabrication.
- **Render**: REST v1 (``api.render.com/v1``); service listing, deploy
  trigger, deploy status.
- **Vercel**: REST (``api.vercel.com``, versioned per endpoint); project
  and deployment listing.
- **Netlify**: REST v1 (``api.netlify.com/api/v1``); site listing, build
  trigger.
- **Neon**: REST v2 (``console.neon.tech/api/v2``); project and branch
  listing, branch creation (the Neon workflow that matters to engineering:
  a database branch per preview environment).

All results are :class:`ProviderResult`s; failures are results.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from jeevs.cloud.rest import RestClient
from jeevs.plugins import ProviderResult


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


class CloudflareClient:
    def __init__(self, token: str, *,
                 base_url: str = "https://api.cloudflare.com/client/v4",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def verify_token(self) -> ProviderResult:
        return await self._rest.call("GET", "/user/tokens/verify",
                                     action="cloudflare.verify_token")

    async def list_zones(self) -> ProviderResult:
        result = await self._rest.call("GET", "/zones", action="cloudflare.list_zones")
        if not result.ok:
            return result
        zones = result.data.get("result") or []
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(zones)} zones",
            output=result.output,
            data={"zones": [{"id": z.get("id"), "name": z.get("name")}
                            for z in zones]},
        )

    async def purge_cache(self, zone_id: str) -> ProviderResult:
        return await self._rest.call(
            "POST", f"/zones/{zone_id}/purge_cache",
            action=f"cloudflare.purge_cache {zone_id}",
            payload={"purge_everything": True},
        )


class RailwayClient:
    """Generic authenticated GraphQL — the schema is the caller's contract."""

    def __init__(self, token: str, *,
                 base_url: str = "https://backboard.railway.app/graphql/v2",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def graphql(self, query: str,
                      variables: Mapping[str, Any] | None = None) -> ProviderResult:
        result = await self._rest.call(
            "POST", "", action="railway.graphql",
            payload={"query": query, "variables": dict(variables or {})},
        )
        if not result.ok:
            return result
        errors = result.data.get("errors")
        if errors:
            return ProviderResult(
                ok=False, action=result.action,
                summary=f"GraphQL errors: {errors[0].get('message', 'unknown')}",
                output=result.output, data=result.data,
            )
        return ProviderResult(
            ok=True, action=result.action, summary="GraphQL query succeeded",
            output=result.output, data=result.data.get("data") or {},
        )


class RenderClient:
    def __init__(self, token: str, *,
                 base_url: str = "https://api.render.com/v1",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def list_services(self) -> ProviderResult:
        result = await self._rest.call("GET", "/services",
                                       action="render.list_services")
        if not result.ok:
            return result
        services = result.data.get("items", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(services)} services",
            output=result.output, data={"services": services},
        )

    async def trigger_deploy(self, service_id: str) -> ProviderResult:
        return await self._rest.call(
            "POST", f"/services/{service_id}/deploys",
            action=f"render.trigger_deploy {service_id}", payload={},
        )

    async def get_deploy(self, service_id: str, deploy_id: str) -> ProviderResult:
        return await self._rest.call(
            "GET", f"/services/{service_id}/deploys/{deploy_id}",
            action=f"render.get_deploy {deploy_id}",
        )


class VercelClient:
    def __init__(self, token: str, *,
                 base_url: str = "https://api.vercel.com",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def list_projects(self) -> ProviderResult:
        result = await self._rest.call("GET", "/v9/projects",
                                       action="vercel.list_projects")
        if not result.ok:
            return result
        projects = result.data.get("projects", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(projects)} projects",
            output=result.output, data={"projects": projects},
        )

    async def list_deployments(self, project: str) -> ProviderResult:
        result = await self._rest.call(
            "GET", "/v6/deployments", params={"projectId": project},
            action=f"vercel.list_deployments {project}",
        )
        if not result.ok:
            return result
        deployments = result.data.get("deployments", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(deployments)} deployments",
            output=result.output, data={"deployments": deployments},
        )


class NetlifyClient:
    def __init__(self, token: str, *,
                 base_url: str = "https://api.netlify.com/api/v1",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def list_sites(self) -> ProviderResult:
        result = await self._rest.call("GET", "/sites", action="netlify.list_sites")
        if not result.ok:
            return result
        sites = result.data.get("items", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(sites)} sites",
            output=result.output, data={"sites": sites},
        )

    async def trigger_build(self, site_id: str) -> ProviderResult:
        return await self._rest.call(
            "POST", f"/sites/{site_id}/builds",
            action=f"netlify.trigger_build {site_id}", payload={},
        )


class NeonClient:
    def __init__(self, token: str, *,
                 base_url: str = "https://console.neon.tech/api/v2",
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(base_url, headers=_bearer(token), client=client)

    async def list_projects(self) -> ProviderResult:
        result = await self._rest.call("GET", "/projects",
                                       action="neon.list_projects")
        if not result.ok:
            return result
        projects = result.data.get("projects", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(projects)} projects",
            output=result.output, data={"projects": projects},
        )

    async def list_branches(self, project_id: str) -> ProviderResult:
        return await self._rest.call(
            "GET", f"/projects/{project_id}/branches",
            action=f"neon.list_branches {project_id}",
        )

    async def create_branch(self, project_id: str, name: str) -> ProviderResult:
        """A database branch — Neon's unit of preview-environment isolation."""
        return await self._rest.call(
            "POST", f"/projects/{project_id}/branches",
            action=f"neon.create_branch {project_id}/{name}",
            payload={"branch": {"name": name}},
        )
