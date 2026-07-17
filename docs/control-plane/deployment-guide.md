# Deployment Guide

How to run a Jeevs control plane, from a laptop to a server, and how to
choose its persistence, model, and cloud backends.

## Install

```bash
pip install -e ".[api,providers,dev]"
```

Extras:

| Extra | Pulls in | For |
|---|---|---|
| `api` | FastAPI, uvicorn, httpx, cryptography | the control plane, CLI, SDK |
| `providers` | anthropic, httpx | real model provider integration |
| `dev` | pytest, ruff, mypy, httpx | development and validation |

The base package (kernel + subsystems + Prime + organization) has only
`pydantic` and `PyYAML` as dependencies and stays importable without any
extra — the control plane is additive.

## Run the server

```bash
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn "jeevs.api:create_app" --factory --host 0.0.0.0 --port 8000
```

`--factory` tells uvicorn to call `create_app()`. The default app builds a
`JeevsPlatform` with the SQLite backend and model backing from the
environment, and manages its lifecycle through the app lifespan. Behind a
reverse proxy, terminate TLS there and forward to uvicorn.

For custom composition (a chosen backend, an injected provider service,
pre-registered cloud providers), build the platform yourself:

```python
# app.py
from jeevs.platform import JeevsPlatform
from jeevs.providers import AnthropicProvider, ProviderService
from jeevs.api import create_app

service = ProviderService()
service.register(AnthropicProvider(api_key="sk-ant-..."), prefixes=("claude-",))
platform = JeevsPlatform(backend="sqlite", providers=service)
app = create_app(platform)
```

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

## First-run bootstrap

```bash
# Mint the first admin key (open only while no key exists).
curl -sX POST localhost:8000/api/v1/admin/keys \
  -H 'content-type: application/json' \
  -d '{"name":"root","scopes":["admin"]}'
# → {"key_id":"...","token":"jvs_...","scopes":["admin"]}   ← store the token now
```

The token is shown once. Store it in a secrets manager; the server keeps
only its hash. Subsequent key issuance requires this admin key.

## Choose a persistence backend

`JeevsPlatform(backend=...)` selects from the persistence registry:

| Backend | Durable | Use |
|---|---|---|
| `memory` | no | tests, ephemeral runs |
| `file` | yes | single-process, human-inspectable KV; SQLite for memory/runs |
| `sqlite` | yes | the default; one database file, WAL, crash recovery |

The run store is also the crash-recovery journal: every workflow transition
is snapshotted, and `GET /api/v1/metrics` plus `jeevs workflow list` show
recoverable runs after a restart. PostgreSQL, Redis, and object storage
register through `PersistenceRegistry` when a deployment can verify them —
the shipped registry ships the three backends whose factories build working
stores, because a registry entry is honest only when it runs.

```python
from jeevs.persistence import default_registry, PersistenceBackend
registry = default_registry()
registry.register(PersistenceBackend(name="postgres", durable=True,
                                     kv=..., memory=..., runs=...))
platform = JeevsPlatform(backend="postgres", persistence=registry)
```

## Configure model backing

Without a model provider, the platform boots and serves every read, but
`execute`/directives fail with a message naming what to configure. Provide
backing by environment (`ANTHROPIC_API_KEY`) or by injecting a
`ProviderService` (see the Provider Guide). The default model is
`claude-opus-4-8`; register additional providers (OpenAI-compatible,
Gemini, local) and use fallback chains for resilience.

## Configure cloud providers

Cloud integrations are composed into the plugin runtime through the cloud
registry (see the Provider Guide). Credentials come from the secrets vault;
build the clients in your composition module and register their capability
implementations. AWS/Azure/Google Cloud require their official CLIs
installed on the host; `AwsCli.available()` and friends report honestly
whether they are.

## State directory

Everything a running platform persists lives under the state directory
(default `.jeevs`, configurable via `kernel.state_dir` or `--state-dir`):

| Path | Contents |
|---|---|
| `kv/` | key/value store (sessions, projects, keys, secrets, settings) |
| `memory/memory.db` | the durable memory store |
| `workflow/runs.db` | the run store + crash-recovery snapshots |
| `vault.key` | the Fernet vault key (`0600`) |
| `workspace/` | the specialist working directory (jailed) |
| `artifacts/` | the local artifact store |

Back up the state directory to preserve keys, secrets, projects, sessions,
and run history. **Protect `vault.key`** — it decrypts every stored secret;
losing it makes secrets unrecoverable, and leaking it exposes them. For
production, inject the vault key from a KMS rather than reading the file.

## Health and operations

- `GET /api/v1/health` — liveness/readiness for a load balancer or
  orchestrator; unauthenticated. Returns `healthy`/`degraded`/`unhealthy`
  from Prime health and plugin availability.
- `GET /api/v1/metrics` — submission/escalation/observation counters and
  per-plugin health; unauthenticated.
- `GET /api/v1/intelligence/dashboard` — the engineering-intelligence
  dashboard (requires `read`).

Escalations pause work until resolved; a deployment should alert on
`escalations_pending > 0` (from `/metrics`) and resolve through the API or
SDK. Because escalation resolution requires an external resolver, a human or
an authorized `execute`-scoped automation must act — Prime cannot self-clear.

## Scaling notes, stated honestly

- The default SQLite backend is single-node. Horizontal scale needs a
  shared durable backend (a PostgreSQL/Redis persistence backend registered
  through the seam) and sticky or shared session state — the seam exists;
  the shipped backends are single-node.
- Prime runs one directive pipeline per submission as a background task
  within a process. A directive that was mid-flight when a process died is
  reported as unfinished after restart (the run store reconstructs its
  saved state), not silently resumed — Prime's public API has no mid-run
  resume, and the platform does not fake one.
