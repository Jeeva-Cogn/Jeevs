# AI providers — configuration guide

Jeevs automatically detects and uses whichever AI provider is available.
Configuration is environment-only: **you never edit code to change
providers.**

## Quick start

```bash
cp .env.example .env        # or export variables in your shell
export GROQ_API_KEY=...     # any one (or several) of the supported keys
jeevs providers             # see what was discovered
jeevs providers health      # real one-token probe per provider
```

## Supported providers

| Provider | Env var | Protocol | Default endpoint | Recommended models |
|---|---|---|---|---|
| Anthropic | `ANTHROPIC_API_KEY` | official SDK | SDK default | `claude-opus-4-8` (flagship), `claude-sonnet-5`, `claude-haiku-4-5-20251001` |
| xAI (Grok) | `GROK_API_KEY` | OpenAI-compatible | `api.x.ai/v1` | `grok-4`, `grok-4-fast` |
| OpenAI | `OPENAI_API_KEY` | OpenAI | `api.openai.com/v1` | `gpt-5`, `gpt-5-mini`, `gpt-4o-mini` |
| Google Gemini | `GEMINI_API_KEY` | Gemini REST | `generativelanguage.googleapis.com` | `gemini-2.5-pro`, `gemini-2.5-flash` |
| OpenRouter | `OPENROUTER_API_KEY` | OpenAI-compatible | `openrouter.ai/api/v1` | `openrouter/auto`, or pin any vendor model |
| GitHub Models | `GITHUB_MODELS_TOKEN` | OpenAI-compatible | `models.github.ai/inference` | `openai/gpt-4o-mini` (catalog is vendor-prefixed) |
| DeepSeek | `DEEPSEEK_API_KEY` | OpenAI-compatible | `api.deepseek.com/v1` | `deepseek-chat`, `deepseek-reasoner` |
| Qwen (DashScope) | `QWEN_API_KEY` | OpenAI-compatible | `dashscope-intl.aliyuncs.com/compatible-mode/v1` | `qwen-max`, `qwen-plus` |
| Mistral | `MISTRAL_API_KEY` | OpenAI-compatible | `api.mistral.ai/v1` | `mistral-large-latest`, `codestral-latest` (code) |
| Cohere | `COHERE_API_KEY` | OpenAI-compatible | `api.cohere.ai/compatibility/v1` | `command-a-03-2025`, `command-r-plus` |
| Groq | `GROQ_API_KEY` | OpenAI-compatible | `api.groq.com/openai/v1` | `llama-3.3-70b-versatile` (very low latency) |
| Together AI | `TOGETHER_API_KEY` | OpenAI-compatible | `api.together.xyz/v1` | `meta-llama/Llama-3.3-70B-Instruct-Turbo` |
| Fireworks AI | `FIREWORKS_API_KEY` | OpenAI-compatible | `api.fireworks.ai/inference/v1` | `accounts/fireworks/models/llama-v3p3-70b-instruct` |
| Hugging Face | `HUGGINGFACE_API_KEY` | OpenAI-compatible | `router.huggingface.co/v1` | hub models, e.g. `meta-llama/Llama-3.3-70B-Instruct` |

Endpoints and model names are catalog *data* cached from vendor
documentation (2026-06); override any of them per deployment without code:

```bash
export JEEVS_OPENAI_MODEL=gpt-5-mini          # JEEVS_<ID>_MODEL
export JEEVS_GROK_BASE_URL=https://api.x.ai/v1  # JEEVS_<ID>_BASE_URL
```

(`<ID>` is the provider id upper-cased with dashes as underscores, e.g.
`GITHUB_MODELS`.)

## How selection works

1. **Discovery** (startup, no network): every catalog provider whose env
   var is set is initialized; the rest are listed as not configured. A
   provider whose adapter cannot be built (e.g. missing SDK) is skipped
   *with the reason recorded* — discovery never crashes.
2. **Priority**: `JEEVS_PROVIDER` (or `jeevs providers switch`) first;
   then configured providers in catalog order; optionally re-ordered by
   policy — `latency` (measured health probes first, fastest first) or
   `cost` (configured pricing; unknown rates keep their order — a price
   is never invented).
3. **Retry**: transient failures (429, 5xx, network) retry with bounded
   exponential backoff on the same provider. Auth failures and invalid
   requests never retry — retrying cannot fix them.
4. **Failover**: when a provider is exhausted, the call moves to the next
   configured provider automatically. This is per call, so **the session
   is never lost** — the next request simply lands on the surviving
   vendor, and the response records who actually answered.
5. **Health**: every real call feeds the provider health tracker;
   `jeevs providers health` runs a genuine one-token completion per
   provider and reports the true outcome and latency.

## No-provider mode

With no key set, nothing crashes. Knowledge, ContextPack, project and
portfolio management, planning, delivery orchestration, memory, workspace
management, documentation, benchmarks, and validation all keep working.
The moment generation is required, Jeevs prints the supported-provider
table with the exact variables to set (also shown by `jeevs providers`).

## Commands

```
jeevs providers                  # discovered providers, current marked (*)
jeevs providers current          # active provider + failover chain
jeevs providers health [id]      # real probe; exit 1 if any provider fails
jeevs providers benchmark --rounds 3   # timed real completions
jeevs providers switch <id>      # prefer a provider (persist: JEEVS_PROVIDER)
jeevs providers auto [--policy latency|cost]  # automatic ordering
```

API keys are never printed by any command.

## Wiring into the runtime

```python
from jeevs.providers import AutoCognition, discover

directory = discover()               # reads the environment
cognition = AutoCognition(directory) # a jeevs.agents.CognitionProvider

# feed the existing seams — specialists, delivery analysts/architects:
#   CognitiveRequirementsAnalyst(cognition), CognitiveArchitect(cognition),
#   bind_governed_organization(..., cognition=cognition)
```

`AutoCognition` fails over across every configured provider per call and,
with none configured, raises a `CognitionError` carrying the guidance
above — the honest no-provider behavior, everywhere the seam is used.
