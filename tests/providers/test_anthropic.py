"""AnthropicProvider drives the official SDK; these tests assert the wire

requests the SDK actually sends and the provider's mapping of responses,
streams, capability data, and typed errors."""

import anthropic
import httpx
import pytest

from jeevs.providers import (
    AnthropicProvider,
    ModelAuthError,
    ModelMessage,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelUnavailableError,
)
from tests.providers.conftest import RecordingTransport, sse_response


def make_provider(handler) -> tuple[AnthropicProvider, RecordingTransport]:
    recording = RecordingTransport(handler)
    client = anthropic.AsyncAnthropic(
        api_key="test-key", http_client=recording.client(), max_retries=0,
    )
    return AnthropicProvider(client=client), recording


def message_json(text: str = "The contract is sound.") -> dict:
    return {
        "id": "msg_01", "type": "message", "role": "assistant",
        "model": "claude-opus-4-8",
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 6},
    }


def request(model: str = "claude-opus-4-8", **overrides) -> ModelRequest:
    fields = dict(
        model=model,
        system="You are a reviewer.",
        messages=(ModelMessage("user", "Review this diff."),),
        max_output_tokens=2000,
    )
    fields.update(overrides)
    return ModelRequest(**fields)


async def test_complete_roundtrip_and_wire_shape() -> None:
    provider, recording = make_provider(
        lambda _req: httpx.Response(200, json=message_json())
    )
    response = await provider.complete(request())
    assert response.content == "The contract is sound."
    assert response.input_tokens == 12 and response.output_tokens == 6
    assert response.provider == "anthropic"

    sent = recording.last_json()
    assert sent["model"] == "claude-opus-4-8"
    assert sent["max_tokens"] == 2000
    assert sent["system"] == "You are a reviewer."
    assert sent["messages"] == [{"role": "user", "content": "Review this diff."}]
    # Opus 4.8 is a 4.6+ model: adaptive thinking, never budget_tokens.
    assert sent["thinking"] == {"type": "adaptive"}


async def test_fable_omits_thinking_entirely() -> None:
    """Fable-class models have thinking always on; any explicit thinking

    configuration is rejected by the API, so none is sent."""
    provider, recording = make_provider(
        lambda _req: httpx.Response(200, json=message_json())
    )
    await provider.complete(request(model="claude-fable-5", temperature=0.2))
    sent = recording.last_json()
    assert "thinking" not in sent
    assert "temperature" not in sent      # not configurable while thinking


async def test_temperature_forwarded_only_without_thinking() -> None:
    provider, recording = make_provider(
        lambda _req: httpx.Response(200, json=message_json())
    )
    await provider.complete(request(model="claude-haiku-4-5", temperature=0.0))
    sent = recording.last_json()
    assert "thinking" not in sent
    assert sent["temperature"] == 0.0


async def test_streaming_deltas_then_completed_with_usage() -> None:
    events = [
        ("message_start", {"type": "message_start", "message": {
            "id": "msg_01", "type": "message", "role": "assistant",
            "model": "claude-opus-4-8", "content": [],
            "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 0}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0,
                                 "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": "Hello"}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": " world"}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                           "usage": {"output_tokens": 5}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    provider, recording = make_provider(lambda _req: sse_response(events))
    received = [event async for event in provider.stream(request())]

    deltas = [e.text for e in received if e.kind == "delta"]
    assert deltas == ["Hello", " world"]
    completed = received[-1]
    assert completed.kind == "completed"
    assert completed.response.content == "Hello world"
    assert completed.response.input_tokens == 12
    assert completed.response.output_tokens == 5
    assert recording.last_json()["stream"] is True


@pytest.mark.parametrize("status, error_type", [
    (401, ModelAuthError),
    (429, ModelRateLimitedError),
    (404, ModelRequestError),
    (400, ModelRequestError),
    (500, ModelUnavailableError),
    (529, ModelUnavailableError),
])
async def test_error_mapping(status: int, error_type: type) -> None:
    provider, _ = make_provider(
        lambda _req: httpx.Response(status, json={"error": {
            "type": "error", "message": f"status {status}"}})
    )
    with pytest.raises(error_type):
        await provider.complete(request())


async def test_retryable_flags_drive_the_service_contract() -> None:
    assert ModelRateLimitedError.retryable is True
    assert ModelUnavailableError.retryable is True
    assert ModelRequestError.retryable is False
    assert ModelAuthError.retryable is False


async def test_capability_discovery_via_models_api() -> None:
    provider, recording = make_provider(
        lambda _req: httpx.Response(200, json={
            "id": "claude-opus-4-8", "type": "model",
            "display_name": "Claude Opus 4.8",
            "created_at": "2026-01-05T00:00:00Z",
            "max_input_tokens": 1_000_000, "max_tokens": 128_000,
        })
    )
    caps = await provider.capabilities("claude-opus-4-8")
    assert caps.context_window == 1_000_000
    assert caps.max_output_tokens == 128_000
    assert caps.display_name == "Claude Opus 4.8"
    assert recording.requests[-1].url.path == "/v1/models/claude-opus-4-8"


async def test_capability_fallback_to_routing_profile() -> None:
    """A Models API response without limits falls back to the routing

    profile table rather than inventing numbers."""
    provider, _ = make_provider(
        lambda _req: httpx.Response(200, json={
            "id": "claude-opus-4-8", "type": "model",
            "display_name": "Claude Opus 4.8",
            "created_at": "2026-01-05T00:00:00Z",
        })
    )
    caps = await provider.capabilities("claude-opus-4-8")
    assert caps.context_window == 200_000       # DEFAULT_PROFILES value
    assert caps.max_output_tokens == 32_000


async def test_count_tokens() -> None:
    provider, recording = make_provider(
        lambda _req: httpx.Response(200, json={"input_tokens": 42})
    )
    count = await provider.count_tokens(request())
    assert count == 42
    assert recording.requests[-1].url.path == "/v1/messages/count_tokens"
