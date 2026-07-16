---
domain: fastapi
authority: 0.9
---

# FastAPI Standards

Rules for FastAPI services, on top of the Python standards. Rule ids:
`API-n`. The reference quality gate for this work is `api-endpoint`
(probe evidence, schema validity, structured errors).

## Structure

- **API-1 — Routers by resource, composed in an app factory.** One
  `APIRouter` per resource module (`routers/invoices.py`), assembled in a
  `create_app()` factory (testability: tests build fresh apps with
  overridden dependencies). No route handlers in `main.py`.
- **API-2 — Layering is one-directional:** routers (HTTP concerns) →
  services (domain logic) → repositories (persistence). Handlers stay thin
  — parse/authorize/delegate/shape; a handler containing business rules or
  raw queries fails review. Domain logic never imports FastAPI.
- **API-3 — Settings via `pydantic-settings`,** one `Settings` class, env-
  driven, validated at startup (fail fast on missing config), injected as a
  dependency — never read from `os.environ` in handlers.

## Contracts

- **API-4 — Every endpoint declares `response_model`** (or a typed return)
  and its error responses. The OpenAPI document is a *promise*: if the spec
  and behavior disagree, the endpoint is broken, and the `api-endpoint`
  gate's probe checks responses against the schema.
- **API-5 — Separate models per direction and layer:** `XCreate` /
  `XUpdate` in, `XRead` out, ORM/storage models never serialized directly.
  Output models enumerate their fields — no accidental column leaks when
  the table grows (SEC-6).
- **API-6 — Version from the first release:** `/api/v1/...`. Breaking a
  published contract means a new version and a deprecation window for the
  old (MIG-8), never an in-place change.
- **API-7 — Errors are structured and uniform:** a single error envelope
  (`{"error": {"code", "message", "detail?", "correlation_id"}}`) via
  exception handlers registered on the app; domain exceptions map to HTTP
  in *one* place. Semantics: 400 malformed / 401 unauthenticated / 403
  unauthorized / 404 absent (or 403-masked per SEC) / 409 conflict / 422
  validation / 5xx *our* fault. Internal messages and stack traces never
  reach the body (SEC-7).

## Runtime behavior

- **API-8 — Async correctly or sync honestly.** `async def` handlers must
  be non-blocking all the way down (PY-8) — one blocking driver call in an
  async handler stalls every request on the worker. A blocking dependency
  means a plain `def` handler (FastAPI threadpools it) until an async
  driver replaces it.
- **API-9 — Dependencies via `Depends` for everything request-scoped:**
  auth context, db sessions, settings. `yield`-dependencies own
  cleanup/commit/rollback. No module-level connections, no globals.
- **API-10 — Collections paginate from day one** (limit+cursor preferred,
  limit+offset acceptable; a maximum limit is enforced server-side), filter
  and sort server-side. An unbounded list endpoint is a production incident
  scheduled for later (PERF-5).
- **API-11 — Correlation and observability:** accept/generate a request id,
  return it in responses and the error envelope, log it on every record;
  expose `/health` (liveness — no dependencies) and `/ready` (readiness —
  checks dependencies). No metrics/health endpoints under `/api/v1`.
- **API-12 — Timeouts and limits on everything outbound and inbound:**
  every outbound client call has an explicit timeout and bounded retries
  (idempotent operations only); request body size limits configured.
  A hung dependency must degrade *this* endpoint, not the process.

## Verification

- **API-13 — Endpoint tests hit the HTTP surface** (`TestClient`/
  `httpx.AsyncClient` against the app factory) covering the success shape,
  each declared error, authz denial, and validation rejection. The
  `api-endpoint` gate requires probe evidence per declared route — the
  tests are how it gets produced cheaply.
