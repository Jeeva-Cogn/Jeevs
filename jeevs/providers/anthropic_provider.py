"""Anthropic provider — the official ``anthropic`` SDK behind the protocol.

API facts encoded here (from the Claude API reference, cached 2026-06-24):

- Default model is ``claude-opus-4-8``; model ids are exact strings, never
  date-suffixed by hand.
- Adaptive thinking (``{"type": "adaptive"}``) is the correct configuration
  for the 4.6+ Opus/Sonnet families; ``budget_tokens`` is rejected there.
  Fable/Mythos-class models have thinking always on and reject any explicit
  configuration — the parameter is omitted entirely. Older models (Haiku
  4.5 and earlier) are called without a thinking parameter.
- When thinking is active, sampling temperature is not configurable; the
  request's temperature is only forwarded on non-thinking calls.
- Capability discovery uses the Models API (``GET /v1/models/{id}``);
  token counting uses ``messages.count_tokens``.

The SDK's typed exceptions map onto the provider error taxonomy so the
service layer can retry/fall back without vendor knowledge.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import anthropic

from jeevs.providers.base import (
    DEFAULT_MODEL,
    ModelAuthError,
    ModelCapabilities,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelResponse,
    ModelUnavailableError,
    StreamEvent,
)
from jeevs.routing import DEFAULT_PROFILES

# Models where thinking must be requested explicitly as adaptive.
_ADAPTIVE_THINKING_MODELS = frozenset({
    "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6",
    "claude-sonnet-5", "claude-sonnet-4-6",
})
# Models where thinking is always on and any configuration is rejected.
_ALWAYS_THINKING_PREFIXES = ("claude-fable", "claude-mythos")


def _map_error(exc: Exception) -> Exception:
    if isinstance(exc, anthropic.AuthenticationError):
        return ModelAuthError(str(exc))
    if isinstance(exc, anthropic.RateLimitError):
        return ModelRateLimitedError(str(exc))
    if isinstance(exc, (anthropic.NotFoundError, anthropic.BadRequestError)):
        return ModelRequestError(str(exc))
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code >= 500:
            return ModelUnavailableError(str(exc))
        return ModelRequestError(str(exc))
    if isinstance(exc, anthropic.APIConnectionError):
        return ModelUnavailableError(str(exc))
    return exc


class AnthropicProvider:
    """Claude models through the official SDK (never raw HTTP)."""

    name = "anthropic"

    def __init__(self, *, api_key: str | None = None,
                 client: anthropic.AsyncAnthropic | None = None) -> None:
        self._client = client or anthropic.AsyncAnthropic(api_key=api_key)

    def _request_kwargs(self, request: ModelRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model or DEFAULT_MODEL,
            "max_tokens": request.max_output_tokens,
            "messages": [
                {"role": m.role, "content": m.content} for m in request.messages
            ],
        }
        if request.system:
            kwargs["system"] = request.system
        model = kwargs["model"]
        thinking = model in _ADAPTIVE_THINKING_MODELS
        if thinking:
            kwargs["thinking"] = {"type": "adaptive"}
        always_on = model.startswith(_ALWAYS_THINKING_PREFIXES)
        if request.temperature is not None and not thinking and not always_on:
            kwargs["temperature"] = request.temperature
        return kwargs

    @staticmethod
    def _text(message: anthropic.types.Message) -> str:
        return "".join(
            block.text for block in message.content if block.type == "text"
        )

    async def complete(self, request: ModelRequest) -> ModelResponse:
        try:
            message = await self._client.messages.create(**self._request_kwargs(request))
        except Exception as exc:                      # noqa: BLE001 — remapped
            raise _map_error(exc) from exc
        return ModelResponse(
            content=self._text(message),
            model=message.model,
            stop_reason=message.stop_reason or "",
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            provider=self.name,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        try:
            async with self._client.messages.stream(**self._request_kwargs(request)) as stream:
                async for text in stream.text_stream:
                    yield StreamEvent("delta", text=text)
                final = await stream.get_final_message()
        except Exception as exc:                      # noqa: BLE001 — remapped
            raise _map_error(exc) from exc
        yield StreamEvent("completed", response=ModelResponse(
            content=self._text(final),
            model=final.model,
            stop_reason=final.stop_reason or "",
            input_tokens=final.usage.input_tokens,
            output_tokens=final.usage.output_tokens,
            provider=self.name,
        ))

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        try:
            info = await self._client.models.retrieve(model_id)
        except Exception as exc:                      # noqa: BLE001 — remapped
            raise _map_error(exc) from exc
        extras = dict(getattr(info, "model_extra", None) or {})

        def _field(name: str) -> int | None:
            value = getattr(info, name, None)
            if value is None:
                value = extras.get(name)
            return int(value) if isinstance(value, int) else None

        # The Models API advertises limits; where a deployment's API version
        # omits them, the routing profile table is the documented fallback.
        profile = DEFAULT_PROFILES.get(model_id)
        context_window = _field("max_input_tokens") or (
            profile.context_window if profile else 0
        )
        max_output = _field("max_tokens") or (profile.max_output if profile else 0)
        if not context_window or not max_output:
            raise ModelRequestError(
                f"no capability data for {model_id!r}: the Models API response "
                "carried no limits and no routing profile exists"
            )
        return ModelCapabilities(
            model_id=info.id,
            context_window=context_window,
            max_output_tokens=max_output,
            display_name=getattr(info, "display_name", "") or "",
            extras=extras,
        )

    async def count_tokens(self, request: ModelRequest) -> int:
        """Exact server-side count via ``messages.count_tokens``."""
        kwargs: dict[str, Any] = {
            "model": request.model or DEFAULT_MODEL,
            "messages": [
                {"role": m.role, "content": m.content} for m in request.messages
            ],
        }
        if request.system:
            kwargs["system"] = request.system
        try:
            counted = await self._client.messages.count_tokens(**kwargs)
        except Exception as exc:                      # noqa: BLE001 — remapped
            raise _map_error(exc) from exc
        return counted.input_tokens
