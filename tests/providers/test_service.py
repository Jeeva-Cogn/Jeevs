"""ProviderService: routing, retry, fallback, health, cost, context checks."""

import pytest

from jeevs.providers import (
    AllModelsFailedError,
    ModelCapabilities,
    ModelMessage,
    ModelPricing,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelResponse,
    NoProviderError,
    ProviderService,
    RetryPolicy,
)


class ScriptedProvider:
    """Answers from a script of responses/exceptions, in order."""

    def __init__(self, name: str, script: list) -> None:
        self._name = name
        self._script = list(script)
        self.calls: list[ModelRequest] = []

    @property
    def name(self) -> str:
        return self._name

    async def complete(self, request: ModelRequest) -> ModelResponse:
        self.calls.append(request)
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def stream(self, request: ModelRequest):
        raise NotImplementedError

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        return ModelCapabilities(model_id, context_window=100_000,
                                 max_output_tokens=8_000)


def response(model: str, provider: str = "scripted") -> ModelResponse:
    return ModelResponse(content="ok", model=model, stop_reason="end_turn",
                         input_tokens=10, output_tokens=5, provider=provider)


def request(model: str = "claude-opus-4-8") -> ModelRequest:
    return ModelRequest(model=model, messages=(ModelMessage("user", "go"),))


def service(**kwargs) -> ProviderService:
    return ProviderService(
        retry=RetryPolicy(attempts=3, base_delay_seconds=0.0), **kwargs,
    )


async def test_exact_route_beats_prefix() -> None:
    svc = service()
    exact = ScriptedProvider("exact", [response("m")])
    prefixed = ScriptedProvider("prefixed", [])
    svc.register(exact, models=("claude-opus-4-8",))
    svc.register(prefixed, prefixes=("claude-",))
    assert svc.provider_for("claude-opus-4-8") is exact
    assert svc.provider_for("claude-sonnet-5") is prefixed


async def test_unknown_model_is_a_clear_error() -> None:
    svc = service()
    with pytest.raises(NoProviderError, match="registered: none"):
        svc.provider_for("claude-opus-4-8")


async def test_duplicate_provider_and_route_rejected() -> None:
    svc = service()
    svc.register(ScriptedProvider("a", []), models=("m-1",))
    with pytest.raises(ValueError, match="already registered"):
        svc.register(ScriptedProvider("a", []), models=("m-2",))
    with pytest.raises(ValueError, match="already routed"):
        svc.register(ScriptedProvider("b", []), models=("m-1",))
    with pytest.raises(ValueError, match="no routes"):
        svc.register(ScriptedProvider("c", []))


async def test_retry_on_retryable_then_success() -> None:
    svc = service()
    provider = ScriptedProvider("anthropic", [
        ModelRateLimitedError("429"),
        ModelRateLimitedError("429"),
        response("claude-opus-4-8"),
    ])
    svc.register(provider, prefixes=("claude-",))
    result = await svc.complete(request())
    assert result.content == "ok"
    assert len(provider.calls) == 3
    health = svc.health_snapshot()["anthropic"]
    assert health["calls"] == 3 and health["failures"] == 2


async def test_non_retryable_error_is_not_retried() -> None:
    svc = service()
    provider = ScriptedProvider("anthropic", [ModelRequestError("bad model")])
    svc.register(provider, prefixes=("claude-",))
    with pytest.raises(AllModelsFailedError):
        await svc.complete(request())
    assert len(provider.calls) == 1


async def test_fallback_chain_reports_the_answering_model() -> None:
    svc = service()
    provider = ScriptedProvider("anthropic", [
        ModelRateLimitedError("429"), ModelRateLimitedError("429"),
        ModelRateLimitedError("429"),                 # primary exhausted
        response("claude-sonnet-5"),                  # fallback answers
    ])
    svc.register(provider, prefixes=("claude-",))
    result = await svc.complete(
        request("claude-opus-4-8"), fallback_models=("claude-sonnet-5",),
    )
    assert result.model == "claude-sonnet-5"
    assert provider.calls[-1].model == "claude-sonnet-5"


async def test_all_models_failed_carries_every_reason() -> None:
    svc = service()
    provider = ScriptedProvider("anthropic", [ModelRequestError("no such model")])
    svc.register(provider, models=("claude-opus-4-8",))
    with pytest.raises(AllModelsFailedError) as excinfo:
        await svc.complete(request(), fallback_models=("unrouted-model",))
    failures = dict(excinfo.value.failures)
    assert "no such model" in failures["claude-opus-4-8"]
    assert "NoProviderError" in failures["unrouted-model"]


async def test_cost_estimation_published_rates_only() -> None:
    svc = service()
    estimate = svc.estimate_cost("claude-opus-4-8", 1_000_000, 100_000)
    assert estimate.input_cost == 5.00
    assert estimate.output_cost == 2.50
    assert estimate.total == 7.50
    # Unknown rate: None, never a fabricated number.
    assert svc.estimate_cost("gpt-5.2", 1000, 100) is None
    svc.add_pricing("gpt-5.2", ModelPricing(1.25, 10.00))
    assert svc.estimate_cost("gpt-5.2", 1_000_000, 0).input_cost == 1.25


async def test_context_window_validation() -> None:
    svc = service()
    caps = ModelCapabilities("m", context_window=10_000, max_output_tokens=4_000)
    assert svc.validate_context(caps, 9_000, 4_000) is None
    assert "window" in svc.validate_context(caps, 11_000, 1_000)
    assert "limit" in svc.validate_context(caps, 1_000, 5_000)
