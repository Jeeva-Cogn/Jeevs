# Release Orchestration

## Purpose
Make releases boring: semver meant literally, one artifact promoted through
environments, consumer-facing changelogs, post-release verification as a
required step, and rollback triggers written before anyone is tired.

## Scope
In: versioning, tagging, changelog assembly, artifact promotion, release
checklists, post-release verification, rollback runbooks, store-track
staging coordination.
Out: pipeline mechanics (pipeline-engineering), image builds
(containerization), migration sequencing (schema-migration — coordinated
here, owned there), feature-flag frameworks (used here, chosen per repo).

## Standards
Binding rules: REL-1..9 (`knowledge/standards/release-standards.md`);
GIT-10 tags (`knowledge/standards/git-standards.md`); Articles I and IX;
production deploys are HIGH risk — operator approval per governance,
every time.

## Patterns
- **Semver rulings at the change, not the release**: every merged PR
  labels its consumer impact (breaking/feature/fix); the release version
  derives from the accumulated labels — the ruling happened in review,
  where the diff was fresh (REL-1).
- **Build once, promote many** (REL-4): the tagged commit builds one
  artifact set; staging and production receive *that* artifact with
  environment config injected; the promotion record links tag → digest →
  environment → verifier.
- **Changelog for consumers** (REL-3): assembled from PR labels+titles,
  then *edited* — what changed in the consumer's terms, what breaks (with
  the migration link), what's deprecated (with the sunset date). The
  commit list is raw material, never the product.
- **The release checklist is a runbook** (REL-5): pre (suite green on the
  release commit, migrations rehearsed, changelog written, rollback
  trigger stated) → deploy → **post-release verification**: health/ready
  probes, key-journey smoke, error/latency dashboards at the moment of
  truth — "deployed" and "verified in production" are different states
  and the report says which (Article I).
- **Rollback designed before deploy** (REL-7): previous artifact still
  promotable, migrations in the window N-1-compatible (MIG-3), and the
  trigger numeric ("error rate > X for Y min, journey Z red → roll back
  first, diagnose after") — written while everyone is fresh.
- **Dark launches decouple deploy from release** (REL-6): incomplete work
  ships behind flags, tested both ways; stale flags are deleted on
  schedule.
- **Store staging for mobile** (REL-9): internal → closed → production
  tracks with vitals gating each promotion; store releases are near-one-way
  so reversibility is bought via staged exposure.

## Anti-patterns
- Releasing from a feature branch or over a red check (REL-2) — the fast
  path *is* the process, just faster.
- Hand-tweaked artifacts between staging and prod ("just one config
  change baked in") — two artifacts, zero validity.
- Changelogs that are commit dumps — consumers don't read diffs.
- "Deployed successfully" with no probe evidence — the unverified claim,
  release edition.
- Rollback plans invented during the incident.

## Templates
Release record:
```
release: invoice-api v2.4.0 (tag -> image digest sha256:...)
changelog: [link]  breaking: none  deprecated: /v1/exports (sunset 2026-10-01)
pre:  suite green @ <sha>; migration 0042 rehearsed (4m, down 20s); rollback
      trigger: 5xx > 1% over 5m OR checkout journey red
deploy: staging 14:02 -> verified (probes+smoke) -> prod 15:10 [operator approval ref]
post: /health 200, /ready 200, smoke 6/6 green, p95 212ms (budget 300),
      error rate 0.2% baseline          [captures attached]
status: VERIFIED IN PRODUCTION
```

## Checklist
- [ ] Version derived from labeled changes; tag annotated, immutable (GIT-10)
- [ ] One artifact; promotion records tag→digest→env
- [ ] Changelog edited for consumers; breaks/deprecations dated
- [ ] Migrations coordinated: rehearsed, window-compatible
- [ ] Rollback trigger numeric and pre-written; previous artifact promotable
- [ ] Post-release verification captured; status says verified, not deployed
- [ ] Flags: new ones tested both ways; stale ones scheduled for deletion

## Validation
COMMAND/HTTP evidence: the post-release probe and smoke captures; the
promotion record linking digests; for mobile, the track-promotion record
with vitals at each gate.

## Review
Judgment checks: could you roll back *right now* — walk the steps
mentally against the current window's migrations? Does the changelog let a
consumer decide whether to upgrade without reading code? Is anything in
this release invalidating the staged artifact (config baked in)?

## Failure modes
- Rollback blocked by a migration → MIG-3 was violated in the window;
  forward-fix is now the only path — the postmortem check is "which
  review missed it".
- Version drift (tag says 2.4, artifact is 2.3+patch) → promotion records
  by digest exist precisely for this; audit the chain.
- Verification theater (probes green, journey broken) → smoke must cover
  the money path, not just liveness; extend the journey set (REL-8's
  added-check rule).
- Flag graveyard → deletion is scheduled at flag creation; a flag without
  a removal date is debt with a switch attached.
