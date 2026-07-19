"""Real model provider integration — Anthropic, OpenAI-compatible, Gemini,

local servers — behind one protocol, one service, and the OS's frozen seams.

Layering, bottom to top:

- :mod:`.base` — the :class:`ModelProvider` protocol, request/response
  types, and the retryable-error taxonomy every provider maps onto.
- :mod:`.anthropic_provider` / :mod:`.openai_compatible` /
  :mod:`.gemini_provider` — one client per wire protocol. Anthropic uses
  the official SDK; the OpenAI-compatible client covers OpenAI *and* local
  model servers (same protocol, different base URL); Gemini is its REST
  API. Transports are injected, so every client is tested hermetically.
- :mod:`.service` — routing by model id, bounded retry, fallback chains,
  health tracking (the plugin runtime's :class:`HealthTracker`), context
  window validation, and cost estimation from published rates.
- :mod:`.cognition` — the adapters that feed the frozen Phase 3 seams:
  specialists' :class:`CognitionProvider` and the plugin runtime's
  ``claude-code`` provider contract.

The frozen OS is untouched: this package satisfies protocols from above.
"""

from jeevs.providers.anthropic_provider import AnthropicProvider
from jeevs.providers.base import (
    DEFAULT_MODEL,
    ModelAuthError,
    ModelCapabilities,
    ModelMessage,
    ModelProvider,
    ModelProviderError,
    ModelRateLimitedError,
    ModelRequest,
    ModelRequestError,
    ModelResponse,
    ModelUnavailableError,
    StreamEvent,
)
from jeevs.providers.catalog import (
    CATALOG_BY_ID,
    PROVIDER_CATALOG,
    SUPPORTED_ENV_VARS,
    ModelRecommendation,
    ProviderSpec,
    missing_provider_guidance,
)
from jeevs.providers.cognition import ModelCognitionProvider, ModelGenerationBackend
from jeevs.providers.discovery import (
    AutoCognition,
    ConfiguredProvider,
    HealthProbe,
    ProviderDirectory,
    discover,
)
from jeevs.providers.gemini_provider import GeminiProvider
from jeevs.providers.openai_compatible import OpenAICompatibleProvider, local_provider
from jeevs.providers.pricing import (
    ANTHROPIC_PRICING,
    CostEstimate,
    ModelPricing,
    estimate_cost,
)
from jeevs.providers.service import (
    AllModelsFailedError,
    NoProviderError,
    ProviderService,
    RetryPolicy,
)

__all__ = [
    "ANTHROPIC_PRICING",
    "CATALOG_BY_ID",
    "DEFAULT_MODEL",
    "PROVIDER_CATALOG",
    "SUPPORTED_ENV_VARS",
    "AllModelsFailedError",
    "AnthropicProvider",
    "AutoCognition",
    "ConfiguredProvider",
    "CostEstimate",
    "GeminiProvider",
    "HealthProbe",
    "ModelAuthError",
    "ModelCapabilities",
    "ModelCognitionProvider",
    "ModelGenerationBackend",
    "ModelMessage",
    "ModelPricing",
    "ModelProvider",
    "ModelProviderError",
    "ModelRateLimitedError",
    "ModelRecommendation",
    "ModelRequest",
    "ModelRequestError",
    "ModelResponse",
    "ModelUnavailableError",
    "NoProviderError",
    "OpenAICompatibleProvider",
    "ProviderDirectory",
    "ProviderService",
    "ProviderSpec",
    "RetryPolicy",
    "StreamEvent",
    "discover",
    "estimate_cost",
    "local_provider",
    "missing_provider_guidance",
]
