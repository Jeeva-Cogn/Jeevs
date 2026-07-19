"""The provider catalog — every supported AI vendor, declared once.

Each :class:`ProviderSpec` states how one vendor integrates: which
environment variable carries its key, which wire protocol serves it
(``anthropic`` — the official SDK; ``gemini`` — Google's REST API;
``openai`` — the ``/chat/completions`` protocol that xAI, OpenAI,
OpenRouter, GitHub Models, DeepSeek, Qwen, Mistral, Cohere, Groq,
Together, Fireworks, and Hugging Face all expose), its base URL, and its
**recommended models** with conservative declared capabilities.

Facts discipline: base URLs and model names below are configuration data
cached from the vendors' published documentation (2026-06). They are
data, not code — a vendor changing a URL or model list is a one-line
catalog edit, and every entry can be overridden per deployment through
``JEEVS_<PROVIDER>_BASE_URL`` / ``JEEVS_<PROVIDER>_MODEL`` without any
code change. Context-window figures are deliberately conservative floors
(the service uses them for pre-flight validation; a smaller-than-actual
window never corrupts a call, an inflated one would).
"""

from __future__ import annotations

from dataclasses import dataclass

from jeevs.providers.base import ModelCapabilities


@dataclass(frozen=True, slots=True)
class ModelRecommendation:
    """One recommended model: id plus its conservative declared limits."""

    model_id: str
    context_window: int
    max_output_tokens: int
    note: str = ""

    def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            model_id=self.model_id,
            context_window=self.context_window,
            max_output_tokens=self.max_output_tokens,
            display_name=self.model_id,
        )


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    """How one vendor integrates, fully declared."""

    provider_id: str                 # "anthropic", "grok", ...
    display_name: str
    env_var: str                     # the API-key environment variable
    protocol: str                    # "anthropic" | "gemini" | "openai"
    base_url: str                    # default endpoint ("" = SDK default)
    models: tuple[ModelRecommendation, ...]
    prefixes: tuple[str, ...] = ()   # model-id prefixes this vendor serves
    max_tokens_field: str = "max_tokens"
    notes: str = ""

    @property
    def default_model(self) -> str:
        return self.models[0].model_id


def _m(model_id: str, window: int = 128_000, output: int = 8_192,
       note: str = "") -> ModelRecommendation:
    return ModelRecommendation(model_id, window, output, note)


PROVIDER_CATALOG: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        provider_id="anthropic", display_name="Anthropic",
        env_var="ANTHROPIC_API_KEY", protocol="anthropic", base_url="",
        models=(
            _m("claude-opus-4-8", 200_000, 32_000, "flagship engineering model"),
            _m("claude-sonnet-5", 200_000, 64_000, "balanced default"),
            _m("claude-haiku-4-5-20251001", 200_000, 8_192, "fast/cheap"),
        ),
        prefixes=("claude-",),
    ),
    ProviderSpec(
        provider_id="grok", display_name="xAI (Grok)",
        env_var="GROK_API_KEY", protocol="openai",
        base_url="https://api.x.ai/v1",
        models=(
            _m("grok-4", 256_000, 16_384, "flagship"),
            _m("grok-4-fast", 128_000, 8_192, "fast tier"),
        ),
        prefixes=("grok-",),
    ),
    ProviderSpec(
        provider_id="openai", display_name="OpenAI",
        env_var="OPENAI_API_KEY", protocol="openai",
        base_url="https://api.openai.com/v1",
        models=(
            _m("gpt-5", 200_000, 32_000, "flagship"),
            _m("gpt-5-mini", 200_000, 16_000, "balanced"),
            _m("gpt-4o-mini", 128_000, 16_384, "fast/cheap"),
        ),
        prefixes=("gpt-", "o3", "o4"),
        max_tokens_field="max_completion_tokens",
    ),
    ProviderSpec(
        provider_id="gemini", display_name="Google Gemini",
        env_var="GEMINI_API_KEY", protocol="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        models=(
            _m("gemini-2.5-pro", 1_000_000, 65_536, "flagship, long context"),
            _m("gemini-2.5-flash", 1_000_000, 65_536, "fast"),
        ),
        prefixes=("gemini-",),
    ),
    ProviderSpec(
        provider_id="openrouter", display_name="OpenRouter",
        env_var="OPENROUTER_API_KEY", protocol="openai",
        base_url="https://openrouter.ai/api/v1",
        models=(
            _m("openrouter/auto", 128_000, 8_192,
               "router picks a model; or pin any vendor/model id"),
        ),
        prefixes=("openrouter/",),
        notes="serves many vendors' models through one key",
    ),
    ProviderSpec(
        provider_id="github-models", display_name="GitHub Models",
        env_var="GITHUB_MODELS_TOKEN", protocol="openai",
        base_url="https://models.github.ai/inference",
        models=(
            _m("openai/gpt-4o-mini", 128_000, 16_384, "hosted catalog model"),
        ),
        prefixes=(),
        notes="uses a GitHub token; catalog models are vendor-prefixed",
    ),
    ProviderSpec(
        provider_id="deepseek", display_name="DeepSeek",
        env_var="DEEPSEEK_API_KEY", protocol="openai",
        base_url="https://api.deepseek.com/v1",
        models=(
            _m("deepseek-chat", 128_000, 8_192, "general"),
            _m("deepseek-reasoner", 128_000, 32_768, "reasoning"),
        ),
        prefixes=("deepseek-",),
    ),
    ProviderSpec(
        provider_id="qwen", display_name="Qwen (DashScope)",
        env_var="QWEN_API_KEY", protocol="openai",
        base_url="https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        models=(
            _m("qwen-max", 128_000, 8_192, "flagship"),
            _m("qwen-plus", 128_000, 8_192, "balanced"),
        ),
        prefixes=("qwen-",),
    ),
    ProviderSpec(
        provider_id="mistral", display_name="Mistral",
        env_var="MISTRAL_API_KEY", protocol="openai",
        base_url="https://api.mistral.ai/v1",
        models=(
            _m("mistral-large-latest", 128_000, 8_192, "flagship"),
            _m("mistral-small-latest", 128_000, 8_192, "fast/cheap"),
            _m("codestral-latest", 256_000, 8_192, "code"),
        ),
        prefixes=("mistral-", "codestral-"),
    ),
    ProviderSpec(
        provider_id="cohere", display_name="Cohere",
        env_var="COHERE_API_KEY", protocol="openai",
        base_url="https://api.cohere.ai/compatibility/v1",
        models=(
            _m("command-a-03-2025", 256_000, 8_192, "flagship"),
            _m("command-r-plus", 128_000, 4_096, "RAG-tuned"),
        ),
        prefixes=("command-",),
        notes="served through Cohere's OpenAI-compatibility endpoint",
    ),
    ProviderSpec(
        provider_id="groq", display_name="Groq",
        env_var="GROQ_API_KEY", protocol="openai",
        base_url="https://api.groq.com/openai/v1",
        models=(
            _m("llama-3.3-70b-versatile", 128_000, 32_768, "fast llama"),
            _m("qwen/qwen3-32b", 128_000, 16_384, "fast qwen"),
        ),
        prefixes=("llama-",),
        notes="low-latency inference hardware",
    ),
    ProviderSpec(
        provider_id="together", display_name="Together AI",
        env_var="TOGETHER_API_KEY", protocol="openai",
        base_url="https://api.together.xyz/v1",
        models=(
            _m("meta-llama/Llama-3.3-70B-Instruct-Turbo", 128_000, 8_192),
            _m("Qwen/Qwen2.5-Coder-32B-Instruct", 32_000, 8_192, "code"),
        ),
        prefixes=("meta-llama/", "Qwen/"),
    ),
    ProviderSpec(
        provider_id="fireworks", display_name="Fireworks AI",
        env_var="FIREWORKS_API_KEY", protocol="openai",
        base_url="https://api.fireworks.ai/inference/v1",
        models=(
            _m("accounts/fireworks/models/llama-v3p3-70b-instruct",
               128_000, 8_192),
        ),
        prefixes=("accounts/fireworks/",),
    ),
    ProviderSpec(
        provider_id="huggingface", display_name="Hugging Face Inference",
        env_var="HUGGINGFACE_API_KEY", protocol="openai",
        base_url="https://router.huggingface.co/v1",
        models=(
            _m("meta-llama/Llama-3.3-70B-Instruct", 128_000, 8_192,
               "via the HF inference router"),
        ),
        prefixes=(),
        notes="the HF router exposes hub models over the OpenAI protocol",
    ),
)

# Convenience lookups.
CATALOG_BY_ID: dict[str, ProviderSpec] = {
    spec.provider_id: spec for spec in PROVIDER_CATALOG
}
SUPPORTED_ENV_VARS: tuple[str, ...] = tuple(
    spec.env_var for spec in PROVIDER_CATALOG
)


def override_env_names(spec: ProviderSpec) -> tuple[str, str]:
    """Per-deployment override variables for a spec (no code changes):
    ``JEEVS_<ID>_BASE_URL`` and ``JEEVS_<ID>_MODEL``."""
    token = spec.provider_id.upper().replace("-", "_")
    return f"JEEVS_{token}_BASE_URL", f"JEEVS_{token}_MODEL"


def missing_provider_guidance() -> str:
    """The message shown when generation is required and nothing is
    configured — names every supported provider and its variable."""
    lines = [
        "No AI provider is configured. Jeevs continues to provide "
        "knowledge, ContextPack, planning, delivery orchestration, memory, "
        "workspaces, documentation, benchmarks, and validation — but "
        "model-backed generation needs a provider.",
        "",
        "Set any of these environment variables to enable one:",
        "",
    ]
    width = max(len(s.env_var) for s in PROVIDER_CATALOG)
    lines.extend(
        f"  {spec.env_var:<{width}}  {spec.display_name} "
        f"(default model: {spec.default_model})"
        for spec in PROVIDER_CATALOG
    )
    lines += ["", "Optional: JEEVS_PROVIDER=<id> to prefer one, "
                  "JEEVS_<ID>_MODEL / JEEVS_<ID>_BASE_URL to override "
                  "models and endpoints. See docs/providers.md."]
    return "\n".join(lines)
