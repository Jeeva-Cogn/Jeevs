---
domain: production
authority: 0.9
---

# Release Standards

Rules for shipping: versioning, the release path, and what happens when a
release is wrong. Releases and deploys are HIGH-risk (outward-facing)
actions under governance — every one is deliberate. Rule ids: `REL-n`.

## Versioning and record

- **REL-1 — Semver, meant literally:** MAJOR = breaking a published
  contract (only via MIG-8's window), MINOR = compatible capability,
  PATCH = compatible fix. Version numbers are promises to consumers, not
  marketing. Tags per GIT-10; app stores add their build-number
  bookkeeping on top without replacing semver.
- **REL-2 — Released from green, on the default branch, only** (Article
  IX; REPO-3): no release from feature branches, no "just this once" with
  a red check. A hotfix follows the same path — small PR, review, green,
  release — just faster; the process *is* the fast path.
- **REL-3 — Every release has a changelog entry written for its
  consumers:** what changed in their terms, what breaks (with the
  migration link), what's deprecated (with the sunset date). Generated
  commit lists are raw material, not the changelog.

## The release path

- **REL-4 — Build once, promote many:** one artifact (image, wheel, APK)
  built from the tagged commit, carried through staging → production
  unchanged — configuration differs per environment (API-3), the artifact
  never does. Rebuilding "the same thing" per environment is how staging
  validates one binary and production runs another.
- **REL-5 — The path is automated, and the checklist is the runbook:**
  pre-release checks (suite green, migrations rehearsed per MIG-6,
  changelog written, rollback identified) → deploy → **post-release
  verification** — health/ready probes, key-journey smoke checks, error
  and latency dashboards at the moment of truth. A release without
  post-verification is a claim without evidence (Article I); "deployed"
  and "verified in production" are different states and reports say
  which.
- **REL-6 — Incomplete work ships dark, releases stay small:** feature
  flags decouple deploy from launch (GIT-5's enabler) — flagged code is
  production code (tested both ways), and stale flags are deleted on a
  schedule (DNA: delete without sentiment). Frequent small releases are
  the standing risk-reduction strategy; a big-bang release requires an
  ADR.

## When it goes wrong

- **REL-7 — Rollback is designed before deploy, with criteria:** the
  previous artifact stays promotable, migrations in the release window
  respect MIG-3 (so old code runs against the new schema), and the
  *rollback trigger* is written down before anyone is tired and
  optimistic at 2 a.m. — error rate X, latency Y, journey Z broken →
  roll back first, diagnose after.
- **REL-8 — A bad release gets a blameless postmortem** when it hit
  users: timeline from the recorded evidence (Article XI), root cause
  (DNA §6 — not "human error"), and the check that would have caught it
  added to REL-5's pre-release list. The postmortem is done when the
  check exists, not when the document does.

## Mobile specifics

- **REL-9 — Store releases stage through tracks** (internal → closed →
  production on Play, phased release on App Store) with crash/vitals
  monitoring gating each promotion — a store release is near-one-way
  (users update slowly), so the reversibility is bought up front via
  staged exposure. Signing keys are release infrastructure: secured per
  SEC-1/3, never in the repo (FLT-10), loss-planned (Play App Signing
  enrollment or documented escrow).
