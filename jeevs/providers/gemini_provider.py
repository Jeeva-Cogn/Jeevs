"""Google Gemini provider — the ``generateContent`` REST API over httpx.

Wire facts encoded here (Generative Language API, ``v1beta``):

- Authentication is the ``x-goog-api-key`` header.
- ``generateContent`` takes ``contents`` (roles ``user``/``model`` — the
  assistant role is mapped), optional ``systemInstruction``, and
  ``generationConfig`` (``maxOutputTokens``, ``temperature``).
- Responses carry ``candidates[].content.parts[].text``, ``finishReason``,
  and ``usageMetadata`` (``promptTokenCount``/``candidatesTokenCount``).
- Streaming is ``streamGenerateContent?alt=sse`` — SSE ``data:`` lines of
  the same chunk shape; the last chunks carry usage.
- Capability discovery is real here: ``GET /models/{model}`` returns
  ``inputTokenLimit``, ``outputTokenLimit``, and ``displayName``.

The transport is injected for hermetic tests, same as the OpenAI client.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from jeevs.providers.base import (
    ModelAuthError,
    ModelCapabilities,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelResponse,
    ModelUnavailableError,
    StreamEvent,
)

_ROLE_MAP = {"user": "user", "assistant": "model"}


def _status_error(status_code: int, body: str) -> Exception:
    detail = f"HTTP {status_code}: {body[:400]}"
    if status_code in (401, 403):
        return ModelAuthError(detail)
    if status_code == 429:
        return ModelRateLimitedError(detail)
    if status_code >= 500:
        return ModelUnavailableError(detail)
    return ModelRequestError(detail)


class GeminiProvider:
    name = "gemini"

    def __init__(self, *, api_key: str,
                 base_url: str = "https://generativelanguage.googleapis.com/v1beta",
                 client: httpx.AsyncClient | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(timeout=120.0)
        self._headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

    def _payload(self, request: ModelRequest) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "contents": [
                {"role": _ROLE_MAP.get(m.role, m.role),
                 "parts": [{"text": m.content}]}
                for m in request.messages
            ],
            "generationConfig": {"maxOutputTokens": request.max_output_tokens},
        }
        if request.system:
            payload["systemInstruction"] = {"parts": [{"text": request.system}]}
        if request.temperature is not None:
            payload["generationConfig"]["temperature"] = request.temperature
        return payload

    @staticmethod
    def _chunk_text(chunk: dict[str, Any]) -> tuple[str, str]:
        """(text, finish_reason) from one response/stream chunk."""
        candidates = chunk.get("candidates") or []
        if not candidates:
            return "", ""
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts)
        return text, candidate.get("finishReason") or ""

    async def complete(self, request: ModelRequest) -> ModelResponse:
        url = f"{self._base_url}/models/{request.model}:generateContent"
        try:
            response = await self._client.post(
                url, json=self._payload(request), headers=self._headers,
            )
        except httpx.TransportError as exc:
            raise ModelUnavailableError(f"{url}: {exc}") from exc
        if response.status_code != 200:
            raise _status_error(response.status_code, response.text)
        data = response.json()
        text, finish = self._chunk_text(data)
        usage = data.get("usageMetadata") or {}
        return ModelResponse(
            content=text,
            model=request.model,
            stop_reason=finish,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
            provider=self.name,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        url = f"{self._base_url}/models/{request.model}:streamGenerateContent?alt=sse"
        parts: list[str] = []
        stop_reason = ""
        input_tokens = output_tokens = 0
        try:
            async with self._client.stream(
                "POST", url, json=self._payload(request), headers=self._headers,
            ) as response:
                if response.status_code != 200:
                    body = (await response.aread()).decode("utf-8", "replace")
                    raise _status_error(response.status_code, body)
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    chunk = json.loads(line[len("data: "):])
                    text, finish = self._chunk_text(chunk)
                    if finish:
                        stop_reason = finish
                    usage = chunk.get("usageMetadata")
                    if usage:
                        input_tokens = int(usage.get("promptTokenCount", 0))
                        output_tokens = int(usage.get("candidatesTokenCount", 0))
                    if text:
                        parts.append(text)
                        yield StreamEvent("delta", text=text)
        except httpx.TransportError as exc:
            raise ModelUnavailableError(f"{url}: {exc}") from exc
        yield StreamEvent("completed", response=ModelResponse(
            content="".join(parts),
            model=request.model,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider=self.name,
        ))

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        url = f"{self._base_url}/models/{model_id}"
        try:
            response = await self._client.get(url, headers=self._headers)
        except httpx.TransportError as exc:
            raise ModelUnavailableError(f"{url}: {exc}") from exc
        if response.status_code != 200:
            raise _status_error(response.status_code, response.text)
        data = response.json()
        return ModelCapabilities(
            model_id=model_id,
            context_window=int(data["inputTokenLimit"]),
            max_output_tokens=int(data["outputTokenLimit"]),
            display_name=data.get("displayName", ""),
        )
