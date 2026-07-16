---
domain: software-engineering
authority: 0.9
---

# Repository Standards

Rules for every repository Jeevs creates or maintains. Rule ids (`REPO-n`)
are stable citation targets for reviews and gate findings.

- **REPO-1 — Every repository answers four questions in its root README:**
  what this is, how to run it, how to test it, how to deploy it (or an
  explicit "not deployable"). A repo failing any of the four is not done
  being created.

- **REPO-2 — One purpose per directory, one map of the layout.** The
  directory structure is documented (in the README or a linked structure
  doc), and a path not on the map should not exist. Empty directories and
  placeholder files never land — a directory is created by its first real
  content.

- **REPO-3 — The default branch always builds, tests, and lints clean.**
  Protected: no direct pushes, no force pushes, required CI green before
  merge. (Constitution Article IX.)

- **REPO-4 — Generated artifacts are never committed.** Build outputs,
  lockfile-derived vendored code, compiled assets, coverage reports —
  ignored, not tracked. Exceptions (e.g. a lockfile itself, generated API
  clients pinned for review) are named in the README with the regeneration
  command. Runtime state directories are git-ignored from day one.

- **REPO-5 — Secrets have no path into the repository.** `.env` is ignored,
  `.env.example` documents required variables with placeholder values, and
  secret scanning runs in CI. A committed secret is treated as leaked:
  rotate first, then clean history. (Constitution Article II.)

- **REPO-6 — Tooling is configured in the repository, not in heads.**
  Formatter, linter, type checker, and test runner configuration live in
  committed config (`pyproject.toml`, `analysis_options.yaml`, …) so every
  environment — human, CI, or agent — gets identical verdicts.

- **REPO-7 — Dependencies are declared with bounded versions and reviewed
  on entry.** Adding a dependency states in the PR: what it's for, why not
  the standard library / an existing dep, license compatibility, and
  maintenance signal. Unbounded (`*`) and hard-pinned-forever both fail
  review; use compatible-range bounds and a lockfile where the ecosystem
  provides one. (Constitution Article VIII.)

- **REPO-8 — CI is the arbiter, and CI runs what developers run.** The CI
  pipeline executes the same commands REPO-6 configured — no CI-only magic,
  no local-only checks. Required jobs at minimum: lint, types, tests, secret
  scan. A check that isn't required is a suggestion, so make checks required
  or delete them.

- **REPO-9 — Repository names and visibility are deliberate.** Kebab-case
  names stating what the thing is (`invoice-api`, not `project-phoenix`);
  private by default; visibility changes are HIGH-risk actions (outward-
  facing) under governance.

- **REPO-10 — Ownership is written down.** Each repository names its owner
  (person or role) and where decisions get recorded (`docs/decisions/`).
  Multi-owner areas use a CODEOWNERS file so review routing is automatic
  rather than tribal.

- **REPO-11 — Licenses are explicit at both ends.** The repository carries
  its own license (or "proprietary — all rights reserved" stated in the
  README), and imported code/assets comply with theirs. Unlicensed
  third-party code does not enter, full stop.

- **REPO-12 — Archive, don't abandon.** A repository no longer maintained
  is archived with a final README note pointing at its successor or its
  reason. Zombie repos that look alive but aren't waste every future
  reader's time.
