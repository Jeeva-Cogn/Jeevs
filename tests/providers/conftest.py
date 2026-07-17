"""Hermetic transports for provider tests.

Every provider takes an injected HTTP client; tests answer with recorded
wire shapes via ``httpx.MockTransport``. The Anthropic tests drive the real
``anthropic`` SDK through the same mechanism (its ``http_client``
parameter), so the request the SDK actually sends — thinking configuration,
model id, system prompt — is asserted, not assumed.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx


class RecordingTransport:
    """MockTransport that keeps every request for assertions."""

    def __init__(self, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.requests: list[httpx.Request] = []
        self._handler = handler
        self.transport = httpx.MockTransport(self._record)

    def _record(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._handler(request)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport)

    def last_json(self) -> dict:
        return json.loads(self.requests[-1].content)


def sse_response(events: list[tuple[str, dict]]) -> httpx.Response:
    """An SSE body from (event-name, data) pairs, Anthropic framing."""
    body = "".join(
        f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events
    )
    return httpx.Response(
        200, content=body.encode(),
        headers={"content-type": "text/event-stream"},
    )


def data_only_sse(chunks: list[str]) -> httpx.Response:
    """An SSE body of bare ``data:`` lines (OpenAI/Gemini framing)."""
    body = "".join(f"data: {chunk}\n\n" for chunk in chunks)
    return httpx.Response(
        200, content=body.encode(),
        headers={"content-type": "text/event-stream"},
    )
