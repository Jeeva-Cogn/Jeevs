"""Provider discovery, automatic routing, and cross-provider failover.

The full mandated matrix, hermetic: single provider, multiple providers,
failover, missing provider, invalid API key, rate limiting, timeout,
recovery, and session continuity — every wire answered by MockTransport.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from jeevs.agents import CognitionError, CognitionRequest
from jeevs.providers import (
    PROVIDER_CATALOG,
    SUPPORTED_ENV_VARS,
    AutoCognition,
    ModelMessage,
    ModelRequest,
    ProviderService,
    RetryPolicy,
    discover,
    missing_provider_guidance,
)


def ok_completion(model: str, text: str = "hello") -> httpx.Response:
    return httpx.Response(200, json={
        "model": model,
        "choices": [{"message": {"content": text},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    })


class ScriptedWire:
    """Answers /chat/completions per provider host, scriptable per call."""

    def __init__(self) -> None:
        self.scripts: dict[str, list[httpx.Response | Exception]] = {}
        self.calls: dict[str, int] = {}

    def script(self, host: str,
               *responses: httpx.Response | Exception) -> None:
        self.scripts.setdefault(host, []).extend(responses)

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls[host] = self.calls.get(host, 0) + 1
        queue = self.scripts.get(host, [])
        item = queue.pop(0) if queue else ok_completion("fallback-model")
        if isinstance(item, Exception):
            raise item
        return item

    def client_factory(self) -> Callable:
        transport = httpx.MockTransport(self.handler)

        def factory(spec) -> httpx.AsyncClient:  # noqa: ANN001
            return httpx.AsyncClient(transport=transport)
        return factory


def fast_service() -> ProviderService:
    return ProviderService(retry=RetryPolicy(attempts=2,
                                             base_delay_seconds=0.001))


def make_directory(env: dict[str, str], wire: ScriptedWire):
    return discover(env, service=fast_service(),
                    client_factory=wire.client_factory())


def cognition_request() -> CognitionRequest:
    return CognitionRequest(purpose="test", method="answer plainly",
                            work_order="say hello", max_output_tokens=64)


# -- discovery ----------------------------------------------------------------

def test_catalog_covers_all_required_env_vars() -> None:
    assert set(SUPPORTED_ENV_VARS) == {
        "GROK_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
        "GEMINI_API_KEY", "OPENROUTER_API_KEY", "GITHUB_MODELS_TOKEN",
        "DEEPSEEK_API_KEY", "QWEN_API_KEY", "MISTRAL_API_KEY",
        "COHERE_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY",
        "FIREWORKS_API_KEY", "HUGGINGFACE_API_KEY",
    }
    assert len(PROVIDER_CATALOG) == 14


def test_single_provider_discovery() -> None:
    wire = ScriptedWire()
    directory = make_directory({"GROQ_API_KEY": "k"}, wire)
    assert [e.spec.provider_id for e in directory.entries] == ["groq"]
    assert directory.current_id() == "groq"
    assert directory.fallback_chain() == ("llama-3.3-70b-versatile",)


def test_multiple_providers_priority_and_switch() -> None:
    wire = ScriptedWire()
    env = {"MISTRAL_API_KEY": "k1", "GROQ_API_KEY": "k2",
           "DEEPSEEK_API_KEY": "k3"}
    directory = make_directory(env, wire)
    # Catalog order among configured: deepseek, mistral, groq.
    assert [e.spec.provider_id for e in directory.ordered()] == [
        "deepseek", "mistral", "groq"]

    # JEEVS_PROVIDER wins.
    preferred = make_directory({**env, "JEEVS_PROVIDER": "groq"}, wire)
    assert preferred.current_id() == "groq"
    assert preferred.fallback_chain()[0] == "llama-3.3-70b-versatile"

    # Runtime switch and back to auto.
    directory.switch("groq")
    assert directory.current_id() == "groq"
    directory.auto()
    assert directory.current_id() == "deepseek"
    with pytest.raises(KeyError, match="not configured"):
        directory.switch("openai")


def test_overrides_change_model_and_endpoint_without_code() -> None:
    wire = ScriptedWire()
    directory = make_directory({
        "OPENAI_API_KEY": "k",
        "JEEVS_OPENAI_MODEL": "gpt-5-custom",
        "JEEVS_OPENAI_BASE_URL": "https://proxy.example/v1",
    }, wire)
    entry = directory.get("openai")
    assert entry.model == "gpt-5-custom"
    assert entry.base_url == "https://proxy.example/v1"
    assert "override outside the catalog" in entry.note


def test_missing_provider_mode_is_safe_and_helpful() -> None:
    directory = make_directory({}, ScriptedWire())
    assert not directory.configured
    assert directory.current_id() is None
    guidance = directory.guidance()
    for env_var in SUPPORTED_ENV_VARS:
        assert env_var in guidance
    assert "Jeevs continues to provide" in guidance
    assert guidance == missing_provider_guidance()


async def test_missing_provider_generation_raises_guidance() -> None:
    cognition = AutoCognition(make_directory({}, ScriptedWire()))
    with pytest.raises(CognitionError) as excinfo:
        await cognition.generate(cognition_request())
    assert "ANTHROPIC_API_KEY" in str(excinfo.value)
    assert "GROK_API_KEY" in str(excinfo.value)


def test_unknown_preferred_provider_is_reported_not_fatal() -> None:
    wire = ScriptedWire()
    directory = make_directory(
        {"GROQ_API_KEY": "k", "JEEVS_PROVIDER": "sentient-toaster"}, wire)
    assert directory.current_id() == "groq"
    assert ("sentient-toaster",
            "JEEVS_PROVIDER names an unknown provider") in directory.skipped


# -- calls: retry, failover, errors -------------------------------------------

async def test_rate_limit_retries_then_succeeds_on_same_provider() -> None:
    wire = ScriptedWire()
    wire.script("api.groq.com",
                httpx.Response(429, json={"error": "slow down"}),
                ok_completion("llama-3.3-70b-versatile", "recovered"))
    directory = make_directory({"GROQ_API_KEY": "k"}, wire)
    response = await directory.service.complete(ModelRequest(
        model="llama-3.3-70b-versatile",
        messages=(ModelMessage("user", "hi"),),
    ))
    assert response.content == "recovered"
    assert wire.calls["api.groq.com"] == 2  # one retry, same provider


async def test_invalid_key_fails_over_without_retry() -> None:
    wire = ScriptedWire()
    wire.script("api.mistral.ai", httpx.Response(401, json={"error": "bad key"}))
    wire.script("api.groq.com",
                ok_completion("llama-3.3-70b-versatile", "groq answers"))
    directory = make_directory(
        {"MISTRAL_API_KEY": "wrong", "GROQ_API_KEY": "k"}, wire)

    cognition = AutoCognition(directory)
    result = await cognition.generate(cognition_request())
    assert result.content == "groq answers"
    assert "provider=groq" in result.notes
    # Auth errors are terminal: exactly one call hit Mistral (no retry).
    assert wire.calls["api.mistral.ai"] == 1


async def test_timeout_fails_over_to_next_provider() -> None:
    wire = ScriptedWire()
    wire.script("api.deepseek.com",
                httpx.ConnectTimeout("connect timed out"),
                httpx.ConnectTimeout("connect timed out"))
    wire.script("api.groq.com",
                ok_completion("llama-3.3-70b-versatile", "still here"))
    directory = make_directory(
        {"DEEPSEEK_API_KEY": "k1", "GROQ_API_KEY": "k2"}, wire)

    result = await AutoCognition(directory).generate(cognition_request())
    assert result.content == "still here"
    # Timeouts are retryable: both attempts burned before failover.
    assert wire.calls["api.deepseek.com"] == 2


async def test_all_providers_down_fails_honestly() -> None:
    wire = ScriptedWire()
    wire.script("api.groq.com",
                httpx.Response(500, text="boom"),
                httpx.Response(500, text="boom"))
    directory = make_directory({"GROQ_API_KEY": "k"}, wire)
    with pytest.raises(CognitionError, match="all models failed"):
        await AutoCognition(directory).generate(cognition_request())


async def test_session_continuity_across_provider_death() -> None:
    """One AutoCognition instance (the session's seam): call 1 answered by
    the primary; the primary dies; call 2 is answered by the fallback —
    the session never sees an outage."""
    wire = ScriptedWire()
    wire.script("api.deepseek.com", ok_completion("deepseek-chat", "first"))
    # Then deepseek dies hard for the rest of the session.
    wire.script("api.deepseek.com",
                httpx.Response(500, text="dead"), httpx.Response(500, text="dead"))
    wire.script("api.groq.com",
                ok_completion("llama-3.3-70b-versatile", "second"))
    directory = make_directory(
        {"DEEPSEEK_API_KEY": "k1", "GROQ_API_KEY": "k2"}, wire)
    cognition = AutoCognition(directory)

    first = await cognition.generate(cognition_request())
    second = await cognition.generate(cognition_request())
    assert first.content == "first" and "provider=deepseek" in first.notes
    assert second.content == "second" and "provider=groq" in second.notes


# -- health, recovery, benchmark, policies ------------------------------------

async def test_health_check_reports_and_recovers() -> None:
    wire = ScriptedWire()
    wire.script("api.groq.com",
                httpx.Response(503, text="warming up"),
                httpx.Response(503, text="warming up"),
                ok_completion("llama-3.3-70b-versatile", "ok"))
    directory = make_directory({"GROQ_API_KEY": "k"}, wire)

    down = (await directory.health_check())[0]
    assert not down.ok and "503" in down.detail
    assert directory.describe()[0]["health"]["ok"] is False

    up = (await directory.health_check())[0]          # provider recovered
    assert up.ok and up.latency_ms >= 0
    assert directory.describe()[0]["health"]["ok"] is True


async def test_benchmark_times_real_calls() -> None:
    wire = ScriptedWire()
    wire.script("api.groq.com", ok_completion("llama-3.3-70b-versatile"),
                ok_completion("llama-3.3-70b-versatile"))
    directory = make_directory({"GROQ_API_KEY": "k"}, wire)
    probes = await directory.benchmark(rounds=2)
    assert probes[0].ok and wire.calls["api.groq.com"] == 2


async def test_latency_policy_orders_by_measured_probes() -> None:
    wire = ScriptedWire()
    wire.script("api.deepseek.com", ok_completion("deepseek-chat"))
    wire.script("api.groq.com", ok_completion("llama-3.3-70b-versatile"))
    directory = make_directory(
        {"DEEPSEEK_API_KEY": "k1", "GROQ_API_KEY": "k2"}, wire)
    await directory.health_check()
    directory.set_policy("latency")
    ordered = [e.spec.provider_id for e in directory.ordered()]
    assert set(ordered) == {"deepseek", "groq"}  # both measured, both first-class
    # An unmeasured provider sorts after measured ones.
    directory._probes.pop("groq")
    assert [e.spec.provider_id for e in directory.ordered()][-1] == "groq"


def test_describe_never_exposes_keys() -> None:
    wire = ScriptedWire()
    directory = make_directory({"GROQ_API_KEY": "super-secret-value"}, wire)
    rendered = json.dumps(directory.describe())
    assert "super-secret-value" not in rendered
