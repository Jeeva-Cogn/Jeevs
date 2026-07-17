# API Reference

The Jeevs control plane is a FastAPI application built by
`jeevs.api.create_app`. Every route lives under `/api/v1`. Interactive,
always-current schema documentation is served at `/docs` (Swagger UI) and
`/openapi.json` — this page is the durable reference for the shape and the
authorization rules; the generated schema is the source of truth for field
types.

## Running it

```bash
pip install -e ".[api,providers]"
export ANTHROPIC_API_KEY=sk-ant-...        # optional; reads work without it
uvicorn "jeevs.api:create_app" --factory --host 0.0.0.0 --port 8000
```

`create_app()` builds a default `JeevsPlatform` (SQLite backend, model
backing from the environment) and manages its lifecycle through the app's
lifespan: the platform starts on startup and stops on shutdown. To control
composition, build the platform yourself and pass it in:
`create_app(my_platform)`.

## Authentication

One scheme: a bearer API key.

```
Authorization: Bearer jvs_<key_id>_<secret>
```

Keys are verified against the platform's key service; only the SHA-256
digest of the secret is stored, and the plaintext is shown exactly once at
issuance. Streaming endpoints take the key as a `?token=` query parameter
because the browser `EventSource`/`WebSocket` APIs cannot set headers.

### Scopes

| Scope | Grants |
|---|---|
| `read` | all inspection: catalog, status, reports, dashboard, analytics, audit-free reads |
| `execute` | submit directives, resolve escalations, manage sessions |
| `manage` | projects, workspaces, settings, secret write/list/delete |
| `admin` | key management, secret rotation, audit log — **implies every scope** |

A request lacking the required scope gets `403` with a message naming the
scope. `/health`, `/metrics`, and `/` are unauthenticated (operational
surface, no engineering content).

### Bootstrap

While no key exists, `POST /api/v1/admin/keys` is open so the first `admin`
key can be minted. The moment any key exists, that route requires `admin`.

## Endpoints

### System (open)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | name, version, API prefix |
| `GET` | `/api/v1/health` | aggregate health: platform, Prime, plugins |
| `GET` | `/api/v1/metrics` | submission/escalation/observation counters |

`GET /health` returns `status` (`healthy`/`degraded`/`unhealthy`),
`started`, `backend`, Prime's health, a plugin availability summary, and
`model_backed` (whether a real model provider is composed).

### Directives (`execute` to submit, `read` to inspect)

| Method | Path | Scope | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/directives` | execute | submit an objective; returns `202` + `submission_id` |
| `GET` | `/api/v1/directives` | read | list submissions with state |
| `GET` | `/api/v1/directives/{id}` | read | one submission's state, phase, directive id |
| `GET` | `/api/v1/directives/{id}/report` | read | the engineering report (`409` until concluded) |

Request body (`POST /directives`):

```json
{
  "statement": "design and implement the invoices API",
  "success_criteria": ["route conforms: GET /api/v1/resource -> 200"],
  "constraints": [],
  "project": "invoice-api",
  "session_id": "",
  "work_items": [
    {"specialist_id": "api-contract-architect", "item_id": "contract",
     "description": "design the invoices api contract"},
    {"specialist_id": "fastapi-runtime-specialist", "item_id": "implement",
     "description": "implement the routes per the contract",
     "depends_on": ["contract"], "risk": "medium"}
  ]
}
```

Each work item is routed through the organization's `work_item_for`, so it
is tagged for its specialist, classed, gated, and budgeted by that
specialist's spec — the API never hand-builds OS internals. Unknown
specialists, duplicate item ids, and invalid risk levels are rejected with
`422`.

### Escalations (`read` / `execute`)

| Method | Path | Scope | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/escalations` | read | pending operator decisions |
| `POST` | `/api/v1/escalations/{id}/resolve` | execute | `{"approved": bool, "note": ""}` |

The resolver is recorded as `operator:<key-name>` — never Prime.

### Catalog (`read`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/organization` | all 35 specialists with placement |
| `GET` | `/api/v1/organization/{id}` | one specialist (mission, escalation path, budgets) |
| `GET` | `/api/v1/skills` | the skill library |
| `GET` | `/api/v1/skills/{id}` | one skill (technologies, requires, sections) |
| `GET` | `/api/v1/plugins` | hosted capability plugins + live health |

### Intelligence (`read`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/intelligence/dashboard` | rendered markdown dashboard (`text/markdown`) |
| `GET` | `/api/v1/intelligence/analytics` | structured analytics answers (JSON) |

### Projects, workspaces, sessions

| Method | Path | Scope | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/projects` | manage | create a project (`409` on duplicate name) |
| `GET` | `/api/v1/projects` | read | list (optionally including archived) |
| `GET` | `/api/v1/projects/{id}` | read | one project |
| `POST` | `/api/v1/projects/{id}/archive` | manage | archive |
| `POST` | `/api/v1/workspaces` | manage | create a workspace (a jailed working dir) |
| `GET` | `/api/v1/workspaces` | read | list |
| `POST` | `/api/v1/sessions` | execute | open a session on a project |
| `GET` | `/api/v1/sessions` | read | list (optionally open-only) |
| `GET` | `/api/v1/sessions/{id}` | read | one session |
| `POST` | `/api/v1/sessions/{id}/checkpoint` | execute | write a versioned recovery point |
| `GET` | `/api/v1/sessions/{id}/recover` | read | session + latest checkpoint |
| `POST` | `/api/v1/sessions/{id}/close` | execute | close (checkpoints then rejected) |

### Admin (`admin` / `manage`)

| Method | Path | Scope | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/admin/keys` | admin¹ | issue a key; returns the token **once** |
| `GET` | `/api/v1/admin/keys` | admin | list key metadata (never secrets) |
| `DELETE` | `/api/v1/admin/keys/{id}` | admin | revoke |
| `GET` | `/api/v1/admin/secrets` | manage | secret **metadata** — never values |
| `PUT` | `/api/v1/admin/secrets` | manage | store/update a secret |
| `DELETE` | `/api/v1/admin/secrets/{env}/{name}` | manage | delete |
| `POST` | `/api/v1/admin/secrets/rotate` | admin | re-encrypt all under a fresh key |
| `GET` | `/api/v1/admin/settings/{scope}/{id}` | read | a settings document + version |
| `PUT` | `/api/v1/admin/settings` | manage | merge updates; bumps version |
| `GET` | `/api/v1/admin/audit` | admin | the audit log |

¹ open only for the very first key (bootstrap).

**There is no route that returns a secret value.** The vault's decrypt path
is reachable only from in-process composition, never over HTTP — a
structural guarantee, not a permission setting.

### Streaming (`read`, token in query)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/events/stream?token=…&after_sequence=0` | Server-Sent Events |
| `WS` | `/api/v1/events/ws?token=…&after_sequence=0` | WebSocket |

Both replay buffered events after `after_sequence`, then follow live
events. A slow consumer loses only its own backlog (bounded queue,
drop-oldest); it can never back-pressure the OS event bus. SSE sends
`: heartbeat` comments and the WebSocket sends `{"kind":"heartbeat"}` every
15 seconds to keep the connection warm.

## Status codes

| Code | Meaning in this API |
|---|---|
| `202` | directive accepted; run in progress |
| `401` | missing/invalid API key |
| `403` | authenticated but under-scoped |
| `404` | unknown submission/project/session/escalation |
| `405` | method not allowed (e.g. attempting to read a secret value) |
| `409` | conflict: report before conclusion, duplicate name, checkpoint on closed session |
| `422` | invalid request body (unknown specialist, bad scope, invalid settings scope) |
