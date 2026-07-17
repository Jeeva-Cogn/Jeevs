"""GeminiProvider: generateContent wire shape, streaming, real discovery."""

import httpx
import pytest

from jeevs.providers import (
    GeminiProvider,
    ModelAuthError,
    ModelMessage,
    ModelRequest,
    ModelUnavailableError,
)
from tests.providers.conftest import RecordingTransport, data_only_sse


def generate_json(text: str = "Answer.") -> dict:
    return {
        "candidates": [{
            "content": {"role": "model", "parts": [{"text": text}]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2},
    }


def make(handler) -> tuple[GeminiProvider, RecordingTransport]:
    recording = RecordingTransport(handler)
    return GeminiProvider(api_key="g-key", client=recording.client()), recording


def request() -> ModelRequest:
    return ModelRequest(
        model="gemini-2.5-pro", system="Be brief.",
        messages=(
            ModelMessage("user", "First question"),
            ModelMessage("assistant", "First answer"),
            ModelMessage("user", "Second question"),
        ),
        max_output_tokens=800,
    )


async def test_complete_roundtrip_and_wire_shape() -> None:
    provider, recording = make(lambda _r: httpx.Response(200, json=generate_json()))
    response = await provider.complete(request())
    assert response.content == "Answer."
    assert (response.input_tokens, response.output_tokens) == (7, 2)
    assert response.stop_reason == "STOP"

    sent = recording.last_json()
    assert recording.requests[-1].url.path.endswith(
        "/models/gemini-2.5-pro:generateContent"
    )
    assert recording.requests[-1].headers["x-goog-api-key"] == "g-key"
    # The assistant role maps to Gemini's "model" role.
    assert [c["role"] for c in sent["contents"]] == ["user", "model", "user"]
    assert sent["systemInstruction"] == {"parts": [{"text": "Be brief."}]}
    assert sent["generationConfig"]["maxOutputTokens"] == 800


async def test_streaming_sse() -> None:
    chunks = [
        '{"candidates":[{"content":{"role":"model","parts":[{"text":"Par"}]}}]}',
        '{"candidates":[{"content":{"role":"model","parts":[{"text":"is"}]},'
        '"finishReason":"STOP"}],'
        '"usageMetadata":{"promptTokenCount":7,"candidatesTokenCount":3}}',
    ]
    provider, recording = make(lambda _r: data_only_sse(chunks))
    events = [e async for e in provider.stream(request())]
    assert [e.text for e in events if e.kind == "delta"] == ["Par", "is"]
    final = events[-1].response
    assert final.content == "Paris"
    assert final.stop_reason == "STOP"
    assert (final.input_tokens, final.output_tokens) == (7, 3)
    assert recording.requests[-1].url.path.endswith(":streamGenerateContent")
    assert recording.requests[-1].url.params["alt"] == "sse"


async def test_error_mapping() -> None:
    provider, _ = make(lambda _r: httpx.Response(403, json={"error": {"code": 403}}))
    with pytest.raises(ModelAuthError):
        await provider.complete(request())

    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")
    provider2, _ = make(boom)
    with pytest.raises(ModelUnavailableError):
        await provider2.complete(request())


async def test_capability_discovery_is_real_here() -> None:
    provider, recording = make(lambda _r: httpx.Response(200, json={
        "name": "models/gemini-2.5-pro",
        "displayName": "Gemini 2.5 Pro",
        "inputTokenLimit": 1_048_576,
        "outputTokenLimit": 65_536,
        "supportedGenerationMethods": ["generateContent"],
    }))
    caps = await provider.capabilities("gemini-2.5-pro")
    assert caps.context_window == 1_048_576
    assert caps.max_output_tokens == 65_536
    assert caps.display_name == "Gemini 2.5 Pro"
    assert recording.requests[-1].method == "GET"
