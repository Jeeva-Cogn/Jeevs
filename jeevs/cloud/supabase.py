"""Supabase — the real implementation of the frozen ``SupabaseProvider``.

Supabase's data plane is PostgREST under ``<project-url>/rest/v1``; both
operations in the contract map directly onto it: table reads are filtered
GETs, and stored procedures are ``rpc/<function>`` POSTs. Authentication
is the project API key sent both as ``apikey`` and as the bearer token —
the documented service pattern.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from jeevs.cloud.rest import RestClient
from jeevs.plugins import ProviderResult


class SupabaseClient:
    def __init__(self, project_url: str, api_key: str, *,
                 client: httpx.AsyncClient | None = None) -> None:
        self._rest = RestClient(f"{project_url.rstrip('/')}/rest/v1",
                                client=client, headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })

    async def query(self, table: str,
                    params: Mapping[str, str]) -> ProviderResult:
        result = await self._rest.call(
            "GET", f"/{table}", action=f"supabase.query {table}", params=params,
        )
        if not result.ok:
            return result
        rows = result.data.get("items", [])
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"{len(rows)} rows from {table}",
            output=result.output, data={"rows": rows},
        )

    async def rpc(self, function: str,
                  payload: Mapping[str, Any]) -> ProviderResult:
        result = await self._rest.call(
            "POST", f"/rpc/{function}", action=f"supabase.rpc {function}",
            payload=payload,
        )
        if not result.ok:
            return result
        return ProviderResult(
            ok=True, action=result.action,
            summary=f"rpc {function} returned",
            output=result.output, data=result.data,
        )
