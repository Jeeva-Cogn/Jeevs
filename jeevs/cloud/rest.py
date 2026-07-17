"""Shared REST machinery for cloud provider clients.

Every cloud client is the same shape: a base URL, an auth header, and a
handful of documented endpoints translated into :class:`ProviderResult`s.
This module owns that shape once. The provider honesty rule from
:mod:`jeevs.plugins.interfaces` is enforced structurally: **failures are
results, not exceptions** — connection errors, non-2xx statuses, and
malformed bodies all come back as ``ok=False`` results with the load-
bearing detail in ``summary``, so plugin health tracking sees every
outcome and a flaky cloud API can never crash a specialist.

Transports are injected (:class:`httpx.AsyncClient`), so every client is
tested against recorded wire shapes without credentials or networks.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import httpx

from jeevs.plugins import ProviderResult

_MAX_OUTPUT = 4_000


def _bounded(text: str) -> str:
    return text if len(text) <= _MAX_OUTPUT else text[:_MAX_OUTPUT] + "…[truncated]"


class RestClient:
    """One authenticated API, results-not-exceptions."""

    def __init__(self, base_url: str, *, headers: Mapping[str, str],
                 client: httpx.AsyncClient | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = dict(headers)
        self._client = client or httpx.AsyncClient(timeout=60.0)

    async def call(self, method: str, path: str, *, action: str,
                   params: Mapping[str, str] | None = None,
                   payload: Mapping[str, Any] | None = None,
                   ok_summary: str = "") -> ProviderResult:
        url = f"{self._base_url}/{path.lstrip('/')}"
        try:
            response = await self._client.request(
                method, url,
                params=dict(params) if params else None,
                json=dict(payload) if payload is not None else None,
                headers=self._headers,
            )
        except httpx.TransportError as exc:
            return ProviderResult(
                ok=False, action=action,
                summary=f"transport failure: {type(exc).__name__}: {exc}",
            )
        body = response.text
        if response.status_code >= 300:
            return ProviderResult(
                ok=False, action=action,
                summary=f"HTTP {response.status_code}",
                output=_bounded(body),
            )
        try:
            data = response.json() if body.strip() else {}
        except json.JSONDecodeError:
            return ProviderResult(
                ok=False, action=action,
                summary=f"HTTP {response.status_code} but non-JSON body",
                output=_bounded(body),
            )
        if not isinstance(data, dict):
            data = {"items": data}
        return ProviderResult(
            ok=True, action=action,
            summary=ok_summary or f"HTTP {response.status_code}",
            output=_bounded(body),
            data=data,
        )
