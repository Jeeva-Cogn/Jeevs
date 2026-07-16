# Configuration Management

## Purpose
Give every service one typed, layered, fail-fast configuration surface:
schema defaults < committed file/env layers < deployment overrides —
validated at startup, secrets excluded by construction.

## Scope
In: settings schemas, layering/precedence, env-var mapping, startup
validation, `.env.example` documentation, per-environment strategy.
Out: secret *storage* (a platform concern; SEC rules govern), feature flags
(release-orchestration), the OS's own config (already built, same pattern).

## Standards
Binding rules: API-3 (`knowledge/standards/fastapi-standards.md`); SEC-1/4
(`knowledge/standards/security-standards.md`); REPO-5/6
(`knowledge/standards/repository-standards.md`); the fail-fast principle
per `docs/subsystems/configuration.md` (the OS's own config is the house
reference implementation of this skill).

## Patterns
- **One `Settings` class per service** via `pydantic-settings`
  `BaseSettings`, `extra="forbid"` so typos fail startup instead of
  silently defaulting.
- **Prefixed env vars with nested delimiter**: `model_config =
  SettingsConfigDict(env_prefix="APP_", env_nested_delimiter="__")` —
  `APP_DB__POOL_SIZE=10` targets `settings.db.pool_size`.
- **Secrets are names here, values elsewhere**: the schema declares
  `db_password: SecretStr`; the value arrives from the process environment
  or a mounted secret file — never from a committed file (SEC-1).
- **Instantiate once at startup, inject everywhere** (API-9): a failed
  validation crashes boot with the precise pydantic error; nothing reads
  `os.environ` after that point (API-3).
- **`.env.example` as executable documentation** (REPO-5): every variable
  name, placeholder value, one-line purpose; CI checks it stays in sync
  with the schema fields.

## Anti-patterns
- `os.getenv("X", "default")` scattered through modules — hidden knobs.
- Committed `.env` files, or real values in `.env.example` (Article II).
- Config that changes behavior silently when a key is misspelled
  (`extra="ignore"`).
- Environment detection (`if ENV == "prod"`) branching logic — configure
  the *values*, not the code path.
- Logging the settings object wholesale — SecretStr protects reprs, but a
  dict-dump defeats it; log the non-secret subset deliberately.

## Templates
```python
class DatabaseSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dsn: PostgresDsn
    pool_size: int = 10
    password: SecretStr

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_", env_nested_delimiter="__", extra="forbid",
    )
    service_name: str = "invoice-api"
    version: str = "0.0.0"          # stamped by the release pipeline
    db: DatabaseSettings
    request_timeout_seconds: float = 10.0
```

## Checklist
- [ ] Single Settings tree, `extra="forbid"` at every level
- [ ] Secrets typed `SecretStr`, sourced from environment only
- [ ] Startup validates and crashes loudly on any error
- [ ] `.env.example` complete, placeholder-valued, committed
- [ ] No `os.environ` reads outside the settings module
- [ ] Every default is a sane production value, documented in-line

## Validation
A test instantiates Settings from a synthetic environment covering every
required variable, and a second proves a misspelled key fails validation.
Startup-with-missing-config captured failing fast as COMMAND evidence.

## Review
Judgment checks: is every tunable in the schema (grep for environ reads)?
Do defaults work in production or only on a laptop? Would rotating any
secret require a code change (it must not — SEC-3)?

## Failure modes
- Works locally, crashes in deploy → environment-specific values baked into
  defaults; defaults must be environment-neutral or required.
- A secret in the repo history → treat as leaked: rotate first (SEC-2).
- Two services parsing the same variable differently → shared names need a
  shared settings module or distinct prefixes.
- Config drift between environments → REL-4: one artifact, env-injected
  values, and the diff between environments is enumerable from the schema.
