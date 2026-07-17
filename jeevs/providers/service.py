"""Provider service — the one place that turns "a model id" into an answer.

Responsibilities, each observable:

- **Routing**: model id → registered provider (exact ids first, then the
  longest matching prefix, so ``claude-`` routes every Claude model while
  a pinned id can still override).
- **Retry**: bounded exponential backoff, only on errors the provider
  declared retryable. A wrong request is never retried.
- **Fallback**: an ordered chain of alternative model ids tried after the
  primary is exhausted; the response says which model actually answered.
- **Health**: every call lands in the same :class:`HealthTracker` the
  plugin runtime uses, per provider — one dashboard vocabulary for every
  external dependency.
- **Cost**: estimates from published rates only (:mod:`.pricing`);
  ``None`` for models without a known rate.

Streaming routes but does not fall back: once deltas have been handed to a
consumer, silently restarting on another model would fabricate a mixed
answer. Callers needing stream resilience call :meth:`complete` instead.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Iterable, Mapping
from dataclasses import dataclass

from jeevs.plugins.health import HealthTracker
from jeevs.providers.base import (
    ModelCapabilities,
    ModelProvider,
    ModelProviderError,
    ModelRequest,
    ModelResponse,
    StreamEvent,
)
from jeevs.providers.pricing import (
    ANTHROPIC_PRICING,
    CostEstimate,
    ModelPricing,
    estimate_cost,
)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    attempts: int = 3                  # total tries per model
    base_delay_seconds: float = 0.5    # doubled per retry
    max_delay_seconds: float = 8.0


class NoProviderError(LookupError):
    """No registered provider serves the requested model id."""


class AllModelsFailedError(ModelProviderError):
    """The primary and every fallback failed; carries each model's reason."""

    def __init__(self, failures: list[tuple[str, str]]) -> None:
        self.failures = failures
        detail = "; ".join(f"{model}: {reason}" for model, reason in failures)
        super().__init__(f"all models failed — {detail}")


class ProviderService:
    def __init__(self, *, retry: RetryPolicy | None = None,
                 health: HealthTracker | None = None,
                 pricing: Mapping[str, ModelPricing] | None = None) -> None:
        self._retry = retry or RetryPolicy()
        self._health = health or HealthTracker()
        self._pricing = dict(ANTHROPIC_PRICING if pricing is None else pricing)
        self._providers: dict[str, ModelProvider] = {}
        self._models: dict[str, str] = {}       # exact model id -> provider name
        self._prefixes: dict[str, str] = {}     # model id prefix -> provider name

    # -- registration / routing ------------------------------------------------

    def register(self, provider: ModelProvider, *, models: Iterable[str] = (),
                 prefixes: Iterable[str] = ()) -> None:
        if provider.name in self._providers:
            raise ValueError(f"provider {provider.name!r} already registered")
        routes = [*models, *prefixes]
        if not routes:
            raise ValueError(f"provider {provider.name!r} registered with no routes")
        self._providers[provider.name] = provider
        for model_id in models:
            if model_id in self._models:
                raise ValueError(f"model {model_id!r} already routed")
            self._models[model_id] = provider.name
        for prefix in prefixes:
            if prefix in self._prefixes:
                raise ValueError(f"prefix {prefix!r} already routed")
            self._prefixes[prefix] = provider.name
        self._health.register(provider.name, "phase-4")

    def provider_for(self, model_id: str) -> ModelProvider:
        name = self._models.get(model_id)
        if name is None:
            matches = [p for p in self._prefixes if model_id.startswith(p)]
            if matches:
                name = self._prefixes[max(matches, key=len)]
        if name is None:
            known = ", ".join(sorted(self._providers)) or "none"
            raise NoProviderError(
                f"no provider serves model {model_id!r} (registered: {known})"
            )
        return self._providers[name]

    def providers(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    # -- calls -------------------------------------------------------------------

    async def _complete_once(self, provider: ModelProvider,
                             request: ModelRequest) -> ModelResponse:
        started = time.monotonic()
        try:
            response = await provider.complete(request)
        except Exception as exc:
            self._health.observe(
                provider.name, ok=False,
                latency_ms=(time.monotonic() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )
            raise
        self._health.observe(
            provider.name, ok=True,
            latency_ms=(time.monotonic() - started) * 1000,
        )
        return response

    async def _complete_with_retry(self, request: ModelRequest) -> ModelResponse:
        provider = self.provider_for(request.model)
        delay = self._retry.base_delay_seconds
        last: Exception | None = None
        for attempt in range(1, self._retry.attempts + 1):
            try:
                return await self._complete_once(provider, request)
            except ModelProviderError as exc:
                last = exc
                if not exc.retryable or attempt == self._retry.attempts:
                    raise
                await asyncio.sleep(delay)
                delay = min(delay * 2, self._retry.max_delay_seconds)
        raise last  # pragma: no cover — loop always returns or raises

    async def complete(self, request: ModelRequest, *,
                       fallback_models: tuple[str, ...] = ()) -> ModelResponse:
        failures: list[tuple[str, str]] = []
        for model_id in (request.model, *fallback_models):
            attempt = ModelRequest(
                model=model_id,
                messages=request.messages,
                system=request.system,
                max_output_tokens=request.max_output_tokens,
                temperature=request.temperature,
            )
            try:
                return await self._complete_with_retry(attempt)
            except (ModelProviderError, NoProviderError) as exc:
                failures.append((model_id, f"{type(exc).__name__}: {exc}"))
        raise AllModelsFailedError(failures)

    async def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        provider = self.provider_for(request.model)
        started = time.monotonic()
        try:
            async for event in provider.stream(request):
                yield event
        except Exception as exc:
            self._health.observe(
                provider.name, ok=False,
                latency_ms=(time.monotonic() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )
            raise
        self._health.observe(
            provider.name, ok=True,
            latency_ms=(time.monotonic() - started) * 1000,
        )

    # -- discovery / cost ----------------------------------------------------------

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        return await self.provider_for(model_id).capabilities(model_id)

    def estimate_cost(self, model_id: str, input_tokens: int,
                      output_tokens: int) -> CostEstimate | None:
        return estimate_cost(self._pricing, model_id, input_tokens, output_tokens)

    def add_pricing(self, model_id: str, pricing: ModelPricing) -> None:
        """Deployments configure rates for non-Anthropic models here."""
        self._pricing[model_id] = pricing

    def health_snapshot(self) -> dict[str, dict[str, object]]:
        return self._health.snapshot()

    def validate_context(self, capabilities: ModelCapabilities,
                         input_tokens: int, max_output_tokens: int) -> str | None:
        """None if the request fits the model's window, else the reason."""
        if input_tokens > capabilities.context_window:
            return (f"input of {input_tokens} tokens exceeds "
                    f"{capabilities.model_id}'s window of "
                    f"{capabilities.context_window}")
        if max_output_tokens > capabilities.max_output_tokens:
            return (f"requested output of {max_output_tokens} tokens exceeds "
                    f"{capabilities.model_id}'s limit of "
                    f"{capabilities.max_output_tokens}")
        return None
