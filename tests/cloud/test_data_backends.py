"""Supabase and Firebase clients: contracts served over documented wires."""

import httpx

from jeevs.cloud import FirebaseClient, SupabaseClient
from jeevs.plugins import ProviderResult
from tests.providers.conftest import RecordingTransport


class FakeTerminal:
    def __init__(self, result: ProviderResult) -> None:
        self.result = result
        self.argvs: list[tuple[str, ...]] = []

    async def run(self, argv, *, timeout_seconds=None):
        self.argvs.append(tuple(argv))
        return self.result


async def test_supabase_query_is_postgrest() -> None:
    recording = RecordingTransport(lambda _r: httpx.Response(200, json=[
        {"id": 1, "status": "open"}, {"id": 2, "status": "open"},
    ]))
    client = SupabaseClient("https://abc.supabase.co", "service-key",
                            client=recording.client())
    result = await client.query("invoices", {"status": "eq.open", "limit": "2"})
    assert result.ok is True
    assert result.summary == "2 rows from invoices"
    assert result.data["rows"][0]["id"] == 1

    request = recording.requests[-1]
    assert request.url.path == "/rest/v1/invoices"
    assert request.url.params["status"] == "eq.open"
    assert request.headers["apikey"] == "service-key"
    assert request.headers["authorization"] == "Bearer service-key"


async def test_supabase_rpc() -> None:
    recording = RecordingTransport(
        lambda _r: httpx.Response(200, json={"total": 41250})
    )
    client = SupabaseClient("https://abc.supabase.co", "service-key",
                            client=recording.client())
    result = await client.rpc("monthly_revenue", {"month": "2026-06"})
    assert result.ok is True and result.data == {"total": 41250}
    assert recording.requests[-1].url.path == "/rest/v1/rpc/monthly_revenue"


async def test_firebase_get_document_via_firestore_rest() -> None:
    recording = RecordingTransport(lambda _r: httpx.Response(200, json={
        "name": "projects/p1/databases/(default)/documents/users/ada",
        "fields": {"name": {"stringValue": "Ada"}},
    }))
    client = FirebaseClient(
        "p1", access_token="oauth-token",
        terminal=FakeTerminal(ProviderResult(True, "x", "y")),
        client=recording.client(),
    )
    result = await client.get_document("users/ada")
    assert result.ok is True
    assert result.data["fields"]["name"]["stringValue"] == "Ada"
    request = recording.requests[-1]
    assert request.url.path == (
        "/v1/projects/p1/databases/(default)/documents/users/ada"
    )
    assert request.headers["authorization"] == "Bearer oauth-token"


async def test_firebase_deploy_goes_through_the_governed_terminal() -> None:
    terminal = FakeTerminal(ProviderResult(
        True, "firebase deploy", "released hosting", output="Deploy complete",
    ))
    client = FirebaseClient("p1", access_token="t", terminal=terminal)
    result = await client.deploy("hosting")
    assert result.ok is True
    assert result.action == "firebase.deploy hosting"
    assert terminal.argvs == [(
        "firebase", "deploy", "--only", "hosting",
        "--project", "p1", "--non-interactive",
    )]
