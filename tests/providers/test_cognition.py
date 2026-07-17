"""The frozen seams, model-fed: cognition adapter and generation backend."""

import pytest

from jeevs.agents import CognitionError, CognitionRequest
from jeevs.providers import (
    ModelCapabilities,
    ModelCognitionProvider,
    ModelGenerationBackend,
    ModelRequest,
    ModelRequestError,
    ModelResponse,
    ProviderService,
    RetryPolicy,
)


class OneAnswerProvider:
    name = "anthropic"

    def __init__(self, content: str = "def add(a, b):\n    return a + b\n") -> None:
        self.content = content
        self.requests: list[ModelRequest] = []

    async def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return ModelResponse(content=self.content, model=request.model,
                             stop_reason="end_turn", input_tokens=120,
                             output_tokens=30, provider=self.name)

    async def stream(self, request: ModelRequest):
        raise NotImplementedError

    async def capabilities(self, model_id: str) -> ModelCapabilities:
        return ModelCapabilities(model_id, 200_000, 32_000)


def make_service(provider) -> ProviderService:
    svc = ProviderService(retry=RetryPolicy(attempts=1, base_delay_seconds=0.0))
    svc.register(provider, prefixes=("claude-",))
    return svc


def cognition_request() -> CognitionRequest:
    return CognitionRequest(
        purpose="implement-endpoint",
        method="PY-3: type everything. API-2: validate at the boundary.",
        work_order="Implement the add() helper.",
        inputs={"module": "calc.py"},
        max_output_tokens=4_000,
    )


async def test_generate_maps_seam_to_model_request_and_back() -> None:
    backend = OneAnswerProvider()
    provider = ModelCognitionProvider(make_service(backend))
    response = await provider.generate(cognition_request())

    assert response.content.startswith("def add")
    # Actual usage flows back — the executor's budget metering depends on it.
    assert (response.input_tokens, response.output_tokens) == (120, 30)
    assert "claude-opus-4-8" in response.notes

    sent = backend.requests[0]
    assert sent.model == "claude-opus-4-8"          # the mandated default
    assert sent.max_output_tokens == 4_000
    assert "implement-endpoint" in sent.system
    assert "PY-3" in sent.system                    # the method travels as system
    assert "Implement the add() helper." in sent.messages[0].content
    assert "calc.py" in sent.messages[0].content    # inputs rendered into prompt


async def test_empty_content_is_a_cognition_error() -> None:
    provider = ModelCognitionProvider(make_service(OneAnswerProvider(content="  ")))
    with pytest.raises(CognitionError, match="empty content"):
        await provider.generate(cognition_request())


async def test_provider_failure_becomes_cognition_error() -> None:
    class FailingProvider(OneAnswerProvider):
        async def complete(self, request: ModelRequest) -> ModelResponse:
            raise ModelRequestError("model retired")

    provider = ModelCognitionProvider(make_service(FailingProvider()))
    with pytest.raises(CognitionError, match="model retired"):
        await provider.generate(cognition_request())


async def test_generation_backend_returns_provider_results() -> None:
    backend = ModelGenerationBackend(make_service(OneAnswerProvider()))
    result = await backend.generate(
        "draft-adr", "One decision per record.", {"topic": "caching"}, 2_000,
    )
    assert result.ok is True
    assert result.action == "generate:draft-adr"
    assert result.data["input_tokens"] == 120
    assert result.output.startswith("def add")


async def test_generation_backend_failure_is_a_result_not_an_exception() -> None:
    class FailingProvider(OneAnswerProvider):
        async def complete(self, request: ModelRequest) -> ModelResponse:
            raise ModelRequestError("no credit")

    backend = ModelGenerationBackend(make_service(FailingProvider()))
    result = await backend.generate("draft-adr", "method", {}, 2_000)
    assert result.ok is False
    assert "no credit" in result.summary
