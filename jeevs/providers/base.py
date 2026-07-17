"""Model provider contracts — one protocol in front of every model API.

The OS routes by model id (:mod:`jeevs.routing`); this layer answers "and
who actually serves that model?". A :class:`ModelProvider` wraps one vendor
API (Anthropic, an OpenAI-compatible server, Gemini) behind four operations:
complete, stream, capability discovery, and a name for health attribution.

Error taxonomy is the retry contract: every provider maps its vendor's
failures onto these types, and :class:`ModelProviderError.retryable` is the
*only* signal the service layer uses to decide between retrying, falling
back, and failing — no provider-specific knowledge leaks upward.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol

DEFAULT_MODEL = "claude-opus-4-8"


@dataclass(frozen=True, slots=True)
class ModelMessage:
    role: str                          # "user" | "assistant"
    content: str


@dataclass(frozen=True, slots=True)
class ModelRequest:
    """One generation request, provider-neutral."""

    model: str
    messages: tuple[ModelMessage, ...]
    system: str = ""
    max_output_tokens: int = 8_000
    temperature: float | None = None


@dataclass(frozen=True, slots=True)
class ModelResponse:
    content: str
    model: str                         # the model that actually answered
    stop_reason: str
    input_tokens: int
    output_tokens: int
    provider: str = ""


@dataclass(frozen=True, slots=True)
class StreamEvent:
    """One streaming increment. ``delta`` events carry text; the final

    ``completed`` event carries the assembled :class:`ModelResponse` with
    usage — consumers that only relay text ignore it, consumers that meter
    budgets require it."""

    kind: str                          # "delta" | "completed"
    text: str = ""
    response: ModelResponse | None = None


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    """What a model can do, discovered from the provider where an API

    exists (Anthropic Models API, Gemini models endpoint) and configured
    where none does (OpenAI-compatible servers)."""

    model_id: str
    context_window: int
    max_output_tokens: int
    supports_streaming: bool = True
    display_name: str = ""
    extras: dict[str, object] = field(default_factory=dict)


class ModelProviderError(RuntimeError):
    """Base failure; ``retryable`` drives the service's retry/fallback."""

    retryable = False


class ModelRateLimitedError(ModelProviderError):
    retryable = True


class ModelUnavailableError(ModelProviderError):
    """Connection failures and server-side (5xx) errors."""

    retryable = True


class ModelRequestError(ModelProviderError):
    """The request itself is wrong (bad model id, invalid parameters);

    retrying the same request cannot succeed."""


class ModelAuthError(ModelProviderError):
    """Missing or rejected credentials; retrying cannot succeed."""


class ModelProvider(Protocol):
    @property
    def name(self) -> str: ...

    async def complete(self, request: ModelRequest) -> ModelResponse: ...

    def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        """Async iterator of ``delta`` events ending with one ``completed``."""
        ...

    async def capabilities(self, model_id: str) -> ModelCapabilities: ...
