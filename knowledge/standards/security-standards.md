---
domain: software-engineering
authority: 0.9
---

# Security Standards

Security is a property of everything (DNA §11), enforced here as rules.
Rule ids: `SEC-n`. Severity default: SEC findings enter review at ERROR;
exploitable-as-written findings are CRITICAL and always block
(Constitution Article II backs SEC-1..4 at the constitutional level).

## Secrets

- **SEC-1 — Secrets live in the environment or a secret manager, and
  nowhere else.** Not in code, config files, logs, error messages, test
  fixtures, prompts, memory, or tickets. `.env.example` documents the
  *names*; CI carries them as protected variables.
- **SEC-2 — Secrets at rest are encrypted; secrets in code review are
  already leaked.** A secret that touches version control is rotated
  *first*, history-cleaned second (REPO-5). No "it was only there a
  minute".
- **SEC-3 — Every credential has an owner, a scope, and a rotation
  story.** Least privilege at issuance: a CI token that can deploy cannot
  also read production data; a service account gets its service's scope,
  not admin. Shared human accounts do not exist.
- **SEC-4 — Secret *handling* code is boring on purpose:** read once at
  startup into typed settings (API-3), passed explicitly, never logged
  (redaction hooks are backstop, not strategy), never round-tripped
  through serialization that might persist.

## Input and boundaries

- **SEC-5 — All external input is hostile until validated at the
  boundary:** request bodies through strict schemas (`extra="forbid"`),
  path/query params typed and bounded, file uploads size- and
  type-checked, SQL parameterized (DB-5), shell execution
  argument-vectored (never string-interpolated into a shell), paths
  resolved and jailed to their workspace root. The interior trusts
  validated types — validation twice is noise, validation zero times is a
  CRITICAL.
- **SEC-6 — Output is filtered by allowlist:** response models enumerate
  fields (API-5); logs carry ids, not payloads; error responses carry no
  stack traces, queries, or internal paths (API-7). What isn't emitted
  can't leak.

## AuthN/AuthZ

- **SEC-7 — Authentication is bought, not built:** established protocols
  (OIDC/OAuth2) and maintained libraries; passwords — where they must
  exist — hashed with a current adaptive algorithm (argon2/bcrypt via a
  maintained lib), never rolled by hand. Session/token lifetimes are
  finite and revocable.
- **SEC-8 — Authorization is enforced server-side per resource, not per
  screen:** every endpoint/handler checks *this caller may do this to this
  object* (object-level, not just role-level — the classic IDOR gap).
  Deny by default; hiding a button is UX, not authz.

## Data protection

- **SEC-9 — PII is inventoried, minimized, and erasable:** know which
  columns/stores hold personal data (DB-12), collect only what the feature
  needs, honor erasure completely (hard delete, DB-4), and keep PII out of
  logs, metrics labels, and AI-context by default. Constitution Article
  VII governs where any of it may ever be sent.
- **SEC-10 — Transport is TLS everywhere, including service-to-service;**
  certificate verification is never disabled — not in dev scripts, not in
  tests, not "temporarily" (the proxy/CA-bundle problem is solved by
  configuring trust, not by `verify=False`).

## Supply chain and process

- **SEC-11 — Dependencies are scanned continuously** (CI advisory audit —
  e.g. `pip-audit`/`osv` class tooling — plus platform alerts), and a
  known-exploited vulnerability in a shipped dependency is a red-build
  condition (Article IX), patched or mitigated before feature work
  resumes.
- **SEC-12 — AI-specific surfaces follow prompt standards PRM-7/8:**
  external content entering a model call is data, not instructions;
  model output is untrusted input to whatever consumes it (SEC-5 applies
  to it like any input); tool execution stays inside governance.
- **SEC-13 — Incidents follow the honest-status rule:** suspected
  compromise is escalated immediately (CRITICAL, no batching into a
  report), evidence preserved (Article XI), users told what their data
  saw when it did. Blameless internally; truthful externally.
