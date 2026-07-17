"""OpenAI-compatible client: the wire protocol OpenAI and local servers share."""

import httpx
import pytest

from jeevs.providers import (
    ModelAuthError,
    ModelCapabilities,
    ModelMessage,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelUnavailableError,
    OpenAICompatibleProvider,
    local_provider,
)
from tests.providers.conftest import RecordingTransport, data_only_sse


def completion_json() -> dict:
    return {
        "id": "chatcmpl-1", "object": "chat.completion", "model": "gpt-5.2",
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": "Done."}}],
        "usage": {"prompt_tokens": 9, "completion_tokens": 3},
    }


def make(handler, **kwargs) -> tuple[OpenAICompatibleProvider, RecordingTransport]:
    recording = RecordingTransport(handler)
    provider = OpenAICompatibleProvider(
        api_key="sk-test", client=recording.client(), **kwargs,
    )
    return provider, recording


def request(model: str = "gpt-5.2") -> ModelRequest:
    return ModelRequest(
        model=model, system="Be terse.",
        messages=(ModelMessage("user", "Summarize."),),
        max_output_tokens=500, temperature=0.1,
    )


async def test_complete_roundtrip_and_wire_shape() -> None:
    provider, recording = make(lambda _r: httpx.Response(200, json=completion_json()))
    response = await provider.complete(request())
    assert response.content == "Done."
    assert response.input_tokens == 9 and response.output_tokens == 3
    assert response.stop_reason == "stop"

    sent = recording.last_json()
    assert sent["model"] == "gpt-5.2"
    assert sent["max_tokens"] == 500
    assert sent["temperature"] == 0.1
    # System prompt travels as the first message in this wire protocol.
    assert sent["messages"][0] == {"role": "system", "content": "Be terse."}
    auth = recording.requests[-1].headers["authorization"]
    assert auth == "Bearer sk-test"


async def test_streaming_sse() -> None:
    chunks = [
        '{"choices":[{"index":0,"delta":{"role":"assistant","content":"Hel"}}],"model":"gpt-5.2"}',
        '{"choices":[{"index":0,"delta":{"content":"lo"}}],"model":"gpt-5.2"}',
        '{"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"model":"gpt-5.2"}',
        '{"choices":[],"usage":{"prompt_tokens":9,"completion_tokens":2},"model":"gpt-5.2"}',
        "[DONE]",
    ]
    provider, recording = make(lambda _r: data_only_sse(chunks))
    events = [e async for e in provider.stream(request())]
    assert [e.text for e in events if e.kind == "delta"] == ["Hel", "lo"]
    final = events[-1].response
    assert final.content == "Hello"
    assert final.stop_reason == "stop"
    assert (final.input_tokens, final.output_tokens) == (9, 2)
    sent = recording.last_json()
    assert sent["stream"] is True
    assert sent["stream_options"] == {"include_usage": True}


async def test_server_without_usage_reports_zero_not_invented() -> None:
    body = completion_json()
    del body["usage"]
    provider, _ = make(lambda _r: httpx.Response(200, json=body))
    response = await provider.complete(request())
    assert (response.input_tokens, response.output_tokens) == (0, 0)


@pytest.mark.parametrize("status, error_type", [
    (401, ModelAuthError), (403, ModelAuthError),
    (429, ModelRateLimitedError),
    (400, ModelRequestError), (404, ModelRequestError),
    (500, ModelUnavailableError), (503, ModelUnavailableError),
])
async def test_error_mapping(status: int, error_type: type) -> None:
    provider, _ = make(lambda _r: httpx.Response(status, json={"error": "x"}))
    with pytest.raises(error_type):
        await provider.complete(request())


async def test_transport_failure_is_unavailable() -> None:
    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")
    provider, _ = make(boom)
    with pytest.raises(ModelUnavailableError):
        await provider.complete(request())


async def test_capabilities_are_configuration_not_guesses() -> None:
    caps = ModelCapabilities("gpt-5.2", context_window=400_000,
                             max_output_tokens=128_000)
    provider, _ = make(lambda _r: httpx.Response(200, json=completion_json()),
                       model_capabilities={"gpt-5.2": caps})
    assert await provider.capabilities("gpt-5.2") is caps
    with pytest.raises(ModelRequestError, match="no configured capabilities"):
        await provider.capabilities("mystery-model")


async def test_local_provider_is_same_protocol_different_endpoint() -> None:
    recording = RecordingTransport(
        lambda _r: httpx.Response(200, json=completion_json())
    )
    provider = local_provider(
        "http://localhost:11434/v1",
        model_capabilities={"qwen3:32b": ModelCapabilities(
            "qwen3:32b", context_window=32_768, max_output_tokens=8_192)},
        client=recording.client(),
    )
    assert provider.name == "local"
    await provider.complete(request(model="qwen3:32b"))
    assert str(recording.requests[-1].url) == "http://localhost:11434/v1/chat/completions"
    assert "authorization" not in recording.requests[-1].headers
