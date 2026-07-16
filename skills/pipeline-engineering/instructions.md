# Pipeline Engineering

## Purpose
Build CI that is the arbiter: required checks that mirror exactly what
developers run, pipelines fast enough to be believed, caching that helps
without lying, and red that means stop.

## Scope
In: pipeline definitions (GitHub Actions as the house platform), required-
check policy, caching, parallelization, runtime budgets, flake quarantine
at the pipeline level.
Out: what the checks *are* (static-analysis-policy, test-suite-design,
dependency-audit configure them), release workflows (release-orchestration
builds on this), self-hosted runner infrastructure.

## Standards
Binding rules: REPO-6/8 (`knowledge/standards/repository-standards.md`);
Article IX (`knowledge/dna/engineering-constitution.md`); GIT-5/8 —
pipelines serve the PR flow (`knowledge/standards/git-standards.md`);
SEC-3 least-privilege for CI credentials
(`knowledge/standards/security-standards.md`).

## Patterns
- **One entrypoint, two callers**: a single task runner target (make/
  script: `check` = lint + types + tests) that developers run locally and
  CI invokes verbatim — parity by construction, not by discipline (REPO-8).
- **Required means required**: the minimum required set — lint, types,
  tests, secret scan, dependency audit — enforced via branch protection;
  a check that isn't required is a suggestion: promote it or delete it.
- **Pipeline runtime is a budget** (PERF-2 applied): parallel jobs per
  tier (unit / integration / analysis fan-out), dependency caching keyed
  on the lockfile hash, container-layer caching for image jobs; the budget
  lives in the repo and a breach is a defect to fix, not a norm to absorb.
- **Least-privilege workflows** (SEC-3): top-level `permissions:` set to
  the minimum (usually `contents: read`), job-level escalation only where
  needed; third-party actions pinned to commit SHAs (supply chain — the
  dependency-audit posture applied to actions); secrets exposed only to
  the jobs that use them, never to fork-triggered runs.
- **Deterministic pipelines**: pinned action SHAs, pinned tool versions
  (from dev deps, not "latest"), lockfile-driven installs — CI that
  resolves differently per run is a flake generator.
- **Failure output is for 3 a.m.**: failing jobs surface the actual error
  (test names, analyzer findings) in the summary, not buried in 10k-line
  logs; artifacts (coverage, reports) uploaded for the gate evidence
  trail.

## Anti-patterns
- CI-only steps developers can't run — the parity violation that breeds
  "works locally" (REPO-8).
- `continue-on-error` on required checks — a quiet hole in Article IX.
- Caches keyed loosely (branch name) serving stale dependencies — cache
  keys derive from the lockfile hash or they lie.
- Unpinned `uses: some/action@v4` in workflows handling secrets.
- Retry-until-green as flake policy — quarantine + fix (TEST-5's protocol
  at pipeline level), never blind reruns of red.

## Templates
```yaml
name: checks
on: {pull_request: {}, push: {branches: [main]}}
permissions: {contents: read}
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<pinned-sha>
      - uses: actions/setup-python@<pinned-sha>
        with: {python-version-file: pyproject.toml}
      - uses: actions/cache@<pinned-sha>
        with:
          path: ~/.cache/pip
          key: pip-${{ hashFiles('**/uv.lock') }}
      - run: make check          # the same target developers run
```
Budget note in-repo: `checks ≤ 6 min p95; integration tier ≤ 3 min`.

## Checklist
- [ ] One runner target; CI invokes it verbatim
- [ ] Required set complete and branch-protected; no advisory limbo
- [ ] Actions SHA-pinned; workflow permissions minimal
- [ ] Caches keyed on lockfile hashes
- [ ] Runtime budget declared; current p95 recorded
- [ ] Failure summaries name the failing thing; evidence artifacts uploaded

## Validation
COMMAND/FILE evidence: a green run on a representative change with timings
against the budget; the parity proof (workflow excerpt showing the shared
target); branch-protection settings capture for the required set.

## Review
Judgment checks: run the local target on a clean machine — does it match
CI's result exactly? What can a malicious PR from a fork reach (secrets,
tokens, caches)? When this pipeline is red, does anyone need to open logs
to know *what* failed?

## Failure modes
- Drift between local and CI results → tool versions unpinned somewhere;
  the dev-deps pin is the fix, not "run it again".
- Pipeline slowly bloats past belief → the budget breach protocol: split
  tiers, cache harder, or cut checks that buy no risk coverage.
- Secret exposure via fork PRs → `pull_request_target` misuse or
  over-scoped permissions; audit triggers and permissions together.
- Cache poisoning across branches → restore-keys too permissive on jobs
  that write caches; writers restrict, readers may fall back.
