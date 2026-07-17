"""Deployment platform clients: documented endpoints, results-not-exceptions."""

import httpx

from jeevs.cloud import (
    CloudflareClient,
    NeonClient,
    NetlifyClient,
    RailwayClient,
    RenderClient,
    VercelClient,
)
from tests.providers.conftest import RecordingTransport


async def test_cloudflare_zones_and_purge() -> None:
    recording = RecordingTransport(lambda r: httpx.Response(200, json={
        "success": True,
        "result": [{"id": "z1", "name": "example.com", "status": "active"}],
    }))
    client = CloudflareClient("cf-token", client=recording.client())

    zones = await client.list_zones()
    assert zones.ok and zones.data["zones"] == [{"id": "z1", "name": "example.com"}]
    assert recording.requests[-1].url.path == "/client/v4/zones"

    purge = await client.purge_cache("z1")
    assert purge.ok is True
    assert recording.requests[-1].url.path == "/client/v4/zones/z1/purge_cache"
    assert recording.last_json() == {"purge_everything": True}


async def test_railway_graphql_success_and_graphql_errors() -> None:
    recording = RecordingTransport(lambda _r: httpx.Response(200, json={
        "data": {"me": {"name": "jeeva"}},
    }))
    client = RailwayClient("rw-token", client=recording.client())
    result = await client.graphql("query { me { name } }")
    assert result.ok is True and result.data == {"me": {"name": "jeeva"}}
    assert recording.last_json()["query"] == "query { me { name } }"

    erroring = RecordingTransport(lambda _r: httpx.Response(200, json={
        "errors": [{"message": "Not Authorized"}],
    }))
    client2 = RailwayClient("rw-token", client=erroring.client())
    failed = await client2.graphql("query { me { name } }")
    assert failed.ok is False
    assert "Not Authorized" in failed.summary


async def test_render_services_and_deploy() -> None:
    recording = RecordingTransport(lambda r: httpx.Response(
        200 if r.method == "GET" else 201,
        json=[{"service": {"id": "srv-1"}}] if r.method == "GET"
        else {"id": "dep-1", "status": "created"},
    ))
    client = RenderClient("r-token", client=recording.client())
    services = await client.list_services()
    assert services.ok and services.summary == "1 services"

    deploy = await client.trigger_deploy("srv-1")
    assert deploy.ok is True
    assert recording.requests[-1].url.path == "/v1/services/srv-1/deploys"


async def test_vercel_projects_and_deployments() -> None:
    recording = RecordingTransport(lambda r: httpx.Response(200, json=(
        {"projects": [{"id": "p1", "name": "site"}]}
        if "/v9/" in r.url.path
        else {"deployments": [{"uid": "d1", "state": "READY"}]}
    )))
    client = VercelClient("v-token", client=recording.client())
    projects = await client.list_projects()
    assert projects.ok and projects.summary == "1 projects"

    deployments = await client.list_deployments("p1")
    assert deployments.ok and deployments.data["deployments"][0]["state"] == "READY"
    assert recording.requests[-1].url.params["projectId"] == "p1"


async def test_netlify_sites_and_build() -> None:
    recording = RecordingTransport(lambda r: httpx.Response(
        200 if r.method == "GET" else 201,
        json=[{"id": "site-1"}] if r.method == "GET" else {"id": "build-1"},
    ))
    client = NetlifyClient("n-token", client=recording.client())
    sites = await client.list_sites()
    assert sites.ok and sites.summary == "1 sites"

    build = await client.trigger_build("site-1")
    assert build.ok is True
    assert recording.requests[-1].url.path == "/api/v1/sites/site-1/builds"


async def test_neon_projects_and_database_branching() -> None:
    recording = RecordingTransport(lambda r: httpx.Response(
        200 if r.method == "GET" else 201,
        json={"projects": [{"id": "np-1"}]} if r.method == "GET"
        else {"branch": {"id": "br-1", "name": "preview-41"}},
    ))
    client = NeonClient("neon-key", client=recording.client())
    projects = await client.list_projects()
    assert projects.ok and projects.summary == "1 projects"

    branch = await client.create_branch("np-1", "preview-41")
    assert branch.ok is True
    assert recording.requests[-1].url.path == "/api/v2/projects/np-1/branches"
    assert recording.last_json() == {"branch": {"name": "preview-41"}}


async def test_platform_failures_are_results() -> None:
    recording = RecordingTransport(
        lambda _r: httpx.Response(401, json={"message": "bad token"})
    )
    result = await RenderClient("bad", client=recording.client()).list_services()
    assert result.ok is False and "HTTP 401" in result.summary
