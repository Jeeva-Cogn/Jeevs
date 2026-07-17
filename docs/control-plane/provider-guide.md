# Provider Guide

Phase 4 supplies the real model and cloud backends behind the seams the OS
left open. This guide covers how they are built, how to compose them, and
the honesty rules that decide what ships "real" versus as a contract.

## Model providers (`jeevs.providers`)

One protocol — `ModelProvider` — sits in front of every model API:
`complete`, `stream`, `capabilities`, and a `name` for health attribution.
Three implementations, one per wire protocol.

### Anthropic — the official SDK

`AnthropicProvider` uses the official `anthropic` package (never raw HTTP),
per the project's SDK-first rule. It encodes the current API facts:

- Default model is **`claude-opus-4-8`**. Model ids are exact strings,
  never date-suffixed by hand.
- **Adaptive thinking** (`{"type": "adaptive"}`) is sent for the 4.6+
  Opus/Sonnet families; `budget_tokens` is never sent (it is rejected
  there). Fable/Mythos-class models have thinking always on and reject any
  explicit configuration, so the parameter is omitted entirely. Older
  models are called with no thinking parameter.
- When thinking is active, sampling temperature is not configurable and is
  only forwarded on non-thinking calls.
- Capability discovery uses the Models API (`GET /v1/models/{id}`); token
  counting uses `messages.count_tokens`.
- The SDK's typed exceptions map onto the provider error taxonomy.

### OpenAI-compatible — OpenAI *and* local servers

`OpenAICompatibleProvider` is the `/chat/completions` wire protocol, which
OpenAI and every local server (Ollama, vLLM, LM Studio, llama.cpp)
implement. The difference between "OpenAI" and "local" is a base URL and
whether an API key is required — `local_provider(...)` is the same class
under the name `local`. Raw HTTP is correct here: the provider *is* the
wire protocol, over an injected `httpx` transport. Because these servers
publish no context-window API, capabilities are **configuration**, not a
guess: ask about an unlisted model and you get an error.

### Gemini — generateContent

`GeminiProvider` is Google's Generative Language REST API. Capability
discovery is real here (`GET /models/{id}` returns token limits).

### The provider service

`ProviderService` is the one place a model id becomes an answer:

- **Routing**: exact model ids first, then the longest matching prefix
  (`claude-` routes every Claude model; a pinned id overrides).
- **Retry**: bounded exponential backoff, only on errors the provider
  declared `retryable`. A malformed request is never retried.
- **Fallback**: an ordered chain of alternate model ids; the response says
  which model actually answered.
- **Health**: every call lands in the plugin runtime's `HealthTracker` —
  one dashboard vocabulary for every external dependency.
- **Cost**: `estimate_cost` uses published rates only (`jeevs.providers.pricing`,
  the Anthropic table); unknown rates return `None`, never a fabricated
  number. Configure non-Anthropic rates with `add_pricing`.
- **Context validation**: `validate_context` rejects requests that exceed a
  model's window or output limit before they are sent.

### Feeding the frozen seams

Two adapters connect the service to the OS's frozen contracts:

- `ModelCognitionProvider` implements the specialists' `CognitionProvider`
  seam — a specialist's method, work order, and inputs become one
  provider-neutral request, and the response's **actual** token usage flows
  back so budget metering stays honest.
- `ModelGenerationBackend` implements the plugin runtime's
  `ClaudeCodeProvider` contract, returning `ProviderResult`s (failures are
  results, so plugin health sees them).

Neither adapter modifies a frozen package; both satisfy protocols.

## Cloud providers (`jeevs.cloud`)

Real clients for the frozen `PROVIDER_INTERFACES`, plus six deployment
platforms. The honesty rule is method-level: an operation exists only when
its path, verb, and auth scheme are documented platform facts.

| Client | Backend | Transport |
|---|---|---|
| `GitHubClient` | GitHub REST v3, one repository | injected `httpx` |
| `SupabaseClient` | PostgREST data plane | injected `httpx` |
| `FirebaseClient` | Firestore REST (reads); `firebase` CLI (deploys) | `httpx` + governed terminal |
| `AwsCli` / `AzureCli` / `GcloudCli` | official CLIs | governed terminal (argv-only) |
| `CloudflareClient` | API v4 | injected `httpx` |
| `RailwayClient` | GraphQL | injected `httpx` |
| `RenderClient` / `VercelClient` / `NetlifyClient` | REST | injected `httpx` |
| `NeonClient` | REST v2 (incl. database branching) | injected `httpx` |

**AWS/Azure/Google Cloud go through their official CLIs, not hand-rolled
REST.** Implementing them as raw REST would mean reimplementing request
signing (SigV4 and friends) — exactly the "never hand-roll security
machinery" line SEC-7 draws. The CLIs are the vendors' supported
integration surface; each provider translates an `invoke(service,
operation, params)` call into an argument vector and runs it through the
injected, governed terminal (argv-only, timeout-bounded, health-tracked).

**Failures are results, not exceptions,** across every client, so a flaky
cloud API can never crash a specialist and health tracking sees every
outcome.

### The cloud registry

`CloudProviderRegistry.register(name, implementation)` validates an
implementation **structurally** against the frozen protocol for that name —
every declared method must exist — before anything can use it. Names not in
`PROVIDER_INTERFACES` or the six platform names are rejected with the known
vocabulary. `available=False` registers a provider honestly as
present-but-unusable (no credentials, CLI not installed), the same
availability discipline as plugin registrations.

## Composing providers into a deployment

```python
from jeevs.providers import AnthropicProvider, ProviderService, ModelCognitionProvider
from jeevs.platform import JeevsPlatform

service = ProviderService()
service.register(AnthropicProvider(api_key="sk-ant-..."), prefixes=("claude-",))

platform = JeevsPlatform(providers=service)   # specialists now model-backed
```

If no provider service and no `ANTHROPIC_API_KEY` are present, the platform
composes `MissingCognition`: it boots and serves everything, but generation
fails with a message naming exactly what to configure. Absence is reported,
never faked.

## Secrets and providers

Provider credentials belong in the secrets vault (`jeevs.platform.secrets`),
encrypted at rest with Fernet. A deployment reads them **in-process** to
build provider clients — the decrypt path is never exposed over HTTP. See
the Security Guide.
