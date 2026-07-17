"""OpenAI-compatible provider — one client for OpenAI and local servers.

The ``/chat/completions`` wire protocol is the de-facto standard local
model servers implement (Ollama, vLLM, LM Studio, llama.cpp all expose it),
so a single client covers both "OpenAI" and "local models": the difference
is a base URL and whether an API key is required. Raw HTTP is correct here
— this provider is exactly the wire protocol, and the transport
(:class:`httpx.AsyncClient`) is injected so tests drive it hermetically.

Wire choices, stated:

- ``max_tokens`` is sent as the output limit — it is the field the
  compatible ecosystem implements. Deployments targeting OpenAI models
  that require ``max_completion_tokens`` set ``max_tokens_field``.
- Streaming uses SSE (``stream: true``) with
  ``stream_options.include_usage`` requested; servers that omit usage
  produce a completed event with zero counts rather than invented ones.
- There is no capability-discovery endpoint that reports context windows,
  so capabilities are configuration: the constructor takes the table, and
  asking about an unlisted model is an error, not a guess.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Mapping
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


def _status_error(response: httpx.Response, body: str) -> Exception:
    detail = f"HTTP {response.status_code}: {body[:400]}"
    if response.status_code in (401, 403):
        return ModelAuthError(detail)
    if response.status_code == 429:
        return ModelRateLimitedError(detail)
    if response.status_code >= 500:
        return ModelUnavailableError(detail)
    return ModelRequestError(detail)


class OpenAICompatibleProvider:
    """``/chat/completions`` over an injected transport."""

    def __init__(self, *, name: str = "openai",
                 base_url: str = "https://api.openai.com/v1",
                 api_key: str | None = None,
                 client: httpx.AsyncClient | None = None,
                 model_capabilities: Mapping[str, ModelCapabilities] | None = None,
                 max_tokens_field: str = "max_tokens") -> None:
        self._name = name
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(timeout=120.0)
        self._capabilities = dict(model_capabilities or {})
        self._max_tokens_field = max_tokens_field
        self._headers = {"Content-Type": "application/json"}
        if api_key:
            self._headers["Authorization"] = f"Bearer {api_key}"

    @property
    def name(self) -> str:
        return self._name

    def _payload(self, request: ModelRequest) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.extend(
            {"role": m.role, "content": m.content} for m in request.messages
        )
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            self._max_tokens_field: request.max_output_tokens,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        return payload

    async def complete(self, request: ModelRequest) -> ModelResponse:
        url = f"{self._base_url}/chat/completions"
        try:
            response = await self._client.post(
                url, json=self._payload(request), headers=self._headers,
            )
        except httpx.TransportError as exc:
            raise ModelUnavailableError(f"{url}: {exc}") from exc
        if response.status_code != 200:
            raise _status_error(response, response.text)
        data = response.json()
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return ModelResponse(
            content=choice["message"].get("content") or "",
            model=data.get("model", request.model),
            stop_reason=choice.get("finish_reason") or "",
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            provider=self._name,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        url = f"{self._base_url}/chat/completions"
        payload = self._payload(request)
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}
        parts: list[str] = []
        model = request.model
        stop_reason = ""
        input_tokens = output_tokens = 0
        try:
            async with self._client.stream(
                "POST", url, json=payload, headers=self._headers,
            ) as response:
                if response.status_code != 200:
                    body = (await response.aread()).decode("utf-8", "replace")
                    raise _status_error(response, body)
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[len("data: "):].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    model = chunk.get("model", model)
                    usage = chunk.get("usage")
                    if usage:
                        input_tokens = int(usage.get("prompt_tokens", 0))
                        output_tokens = int(usage.get("completion_tokens", 0))
                    for choice in chunk.get("choices", []):
                        if choice.get("finish_reason"):
                            stop_reason = choice["finish_reason"]
                        text = (choice.get("delta") or {}).get("content")
                        if text:
                            parts.append(text)
                            yield StreamEvent("delta", text=text)
        except httpx.TransportError as exc:
            raise ModelUnavailableError(f"{url}: {exc}") from exc
        yield StreamEvent("completed", response=ModelResponse(
            content="".join(parts),
            model=model,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider=self._name,
        ))

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        try:
            return self._capabilities[model_id]
        except KeyError:
            raise ModelRequestError(
                f"{self._name}: no configured capabilities for {model_id!r} — "
                "OpenAI-compatible servers publish no limits API; configure "
                "the model in model_capabilities"
            ) from None


def local_provider(base_url: str, *,
                   model_capabilities: Mapping[str, ModelCapabilities],
                   client: httpx.AsyncClient | None = None,
                   api_key: str | None = None) -> OpenAICompatibleProvider:
    """A local model server (Ollama/vLLM/llama.cpp) — the same wire

    protocol under the provider name ``local``."""
    return OpenAICompatibleProvider(
        name="local", base_url=base_url, api_key=api_key,
        client=client, model_capabilities=model_capabilities,
    )
