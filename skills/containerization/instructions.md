# Containerization

## Purpose
Build container images that are minimal, reproducible, and identical
everywhere they run: multi-stage builds, runtime-injected configuration,
non-root execution, and compose files that give local the production shape.

## Scope
In: Dockerfiles, image layering and caching, base-image policy, compose
topologies, image hygiene (size, users, secrets).
Out: registries and orchestration platforms (deployment infrastructure),
CI wiring (pipeline-engineering), what the app reads at runtime
(configuration-management).

## Standards
Binding rules: REL-4 build-once (`knowledge/standards/release-standards.md`);
API-3 config-at-runtime (`knowledge/standards/fastapi-standards.md`);
Article II — no secret survives in a layer
(`knowledge/dna/engineering-constitution.md`); REPO-4 — images are
artifacts, never committed.

## Patterns
- **Multi-stage: build heavy, run light**: builder stage installs
  compilers/dev deps and produces wheels/artifacts; the runtime stage
  copies only what runs. Python runtime base: the current slim official
  image, digest-pinned for releases.
- **Layer order by change frequency**: lockfile copy + dependency install
  before source copy — source edits then reuse the dependency layer; a
  `.dockerignore` (VCS dir, caches, tests, .env) keeps the context honest
  and the cache stable.
- **Non-root by default**: create an unprivileged user in the runtime
  stage, `USER app`, writable paths made explicit — root-in-container is a
  finding needing justification.
- **Configuration enters at run time** (API-3/REL-4): env vars and mounted
  secrets; an image that differs per environment is two artifacts
  masquerading as one. Build args never carry secrets — they persist in
  layer history (Article II).
- **The image states how it dies and how it's probed**: exec-form
  ENTRYPOINT (signal delivery for graceful shutdown), and the compose/
  deploy layer wires `/health`-based checks — the container contract
  matches the service's probe design.
- **Compose = production shape locally**: same image lineage, same env-var
  names, service dependencies with healthcheck-based `depends_on` — dev
  parity is the point, not convenience shortcuts that diverge.

## Anti-patterns
- `COPY . .` before dependency install — every edit busts the whole cache.
- Secrets via build args or baked files — layer history remembers
  (Article II); runtime injection only.
- `latest` base tags in release builds — unpinned means unreproducible.
- Single-stage images shipping compilers and test deps to production.
- Config files baked per environment (REL-4 violation at the image level).
- Ignoring image size growth — size regressions are visible events, watch
  them like any budget.

## Templates
```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv export --frozen -o req.txt \
 && pip wheel --no-cache-dir -r req.txt -w /wheels
COPY . .
RUN pip wheel --no-cache-dir . -w /wheels

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /srv
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels
USER app
EXPOSE 8000
ENTRYPOINT ["uvicorn", "service.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
```
(Adapt the lock/export step to the repo's actual toolchain; the shape —
lock first, wheels in builder, slim non-root runtime — is the pattern.)

## Checklist
- [ ] Multi-stage; runtime stage carries no build tooling
- [ ] Dependency layers before source layers; .dockerignore present
- [ ] Non-root user; writable paths explicit
- [ ] Zero secrets in args, layers, or files; config via env at run
- [ ] Base image digest-pinned for releases
- [ ] Exec-form entrypoint; graceful-shutdown signal path verified
- [ ] Compose runs the same image lineage with prod-shaped wiring

## Validation
BUILD evidence: clean-checkout build succeeds; the container starts and
passes its health probe (captured); image size recorded against the
previous release; a layer-history inspection shows no secret material.

## Review
Judgment checks: could this image be promoted dev→staging→prod unchanged
(REL-4 truth test)? What does SIGTERM actually do to in-flight requests?
Does anything in the runtime stage exist "just in case" (delete it)?

## Failure modes
- Works in compose, fails in prod → env-var name drift; the settings
  schema + one compose file as the single wiring truth.
- Cache never hits in CI → context includes volatile files; fix
  .dockerignore and layer order before buying cache infrastructure.
- Image bloat creep → multi-stage discipline slipped or a dep grew; the
  size record per release makes it a diff, not archaeology.
- Zombie processes / ignored signals → shell-form entrypoint or PID-1
  mishandling; exec form, and an init shim only if the app spawns children.
