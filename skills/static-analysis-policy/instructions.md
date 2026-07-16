# Static Analysis Policy

## Purpose
Make everything a machine can catch, machine-caught: strict, committed
analyzer configuration identical local-vs-CI, custom rules for house
defects, disciplined suppressions, and incremental tightening on legacy
code.

## Scope
In: ruff/mypy/dart-analyzer configuration, custom rule authoring,
suppression policy, debt triage and ratchet strategy, parity enforcement.
Out: running reviews (REV standards govern humans), the CI wiring itself
(pipeline-engineering hosts what this skill configures), formatting wars
(the formatter's defaults are the decision).

## Standards
Binding rules: REPO-6/8 (`knowledge/standards/repository-standards.md`);
PY-3/5 strictness targets (`knowledge/standards/python-standards.md`);
FLT-3 (`knowledge/standards/flutter-standards.md`); REV-6 — style nits
belong in tooling (`knowledge/standards/review-standards.md`).

## Patterns
- **Config is committed policy** (REPO-6): `pyproject.toml` carries ruff
  (rule families selected deliberately: E,F,I,UP,B,SIM as the floor; add
  ASYNC, S(bandit-class), RUF as the codebase supports them) and
  `mypy --strict`; `analysis_options.yaml` pins flutter_lints or stricter.
  The config file diff *is* the policy change process.
- **Parity by construction**: CI runs the same commands developers run —
  one make/script target both invoke (REPO-8); a divergence is a defect in
  itself.
- **Suppression hygiene**: every `# noqa`/`# type: ignore[code]`/
  `// ignore:` carries the specific code and a reason on the same line;
  blanket file-level ignores only in generated code. A scheduled grep
  reviews suppression counts per module — growth is a finding.
- **The ratchet for legacy code** (MIG-10 applied to analysis): strict
  config with a frozen per-module exclusion list; the list only shrinks;
  new modules are born strict. Never lower the global bar to admit old
  debt.
- **Custom rules from recurring review findings**: when the same human
  finding appears three times, encode it (ruff custom selection, a small
  AST checker, or dart custom_lint) — review findings are the rule
  backlog (the automate-the-second-occurrence trait, applied).
- **New-analyzer adoption protocol**: run in report-only on the whole
  tree, triage classes of findings, fix-or-exclude explicitly, then
  promote to required — never land a new gate red-by-default.

## Anti-patterns
- CI-only strictness developers can't reproduce (REPO-8 violation).
- `# type: ignore` without the error code — hides future, different errors.
- Lowering global strictness to onboard one legacy module — the ratchet
  exists for this.
- Analysis debt "cleanup sprints" that regress next month — the ratchet +
  born-strict rule is the durable fix.
- Adding rule families wholesale without triage — a wall of new warnings
  teaches everyone to ignore the tool.

## Templates
```toml
[tool.ruff.lint]
select = ["E","F","I","UP","B","SIM","ASYNC","RUF"]
[tool.ruff.lint.per-file-ignores]
"generated/**" = ["ALL"]              # generated code only; attributed

[tool.mypy]
strict = true
# ratchet: shrink-only list, one line per module with the tracking issue
[[tool.mypy.overrides]]
module = ["legacy.billing.*"]         # JEEVS-142: migrate to typed by Q4
disallow_untyped_defs = false
```
Suppression form: `x = load(path)  # type: ignore[no-any-return]  # upstream untyped, wrapped at boundary`

## Checklist
- [ ] Analyzer configs committed; one invocation target shared by CI + devs
- [ ] Zero uncoded/unreasoned suppressions in the diff
- [ ] Ratchet list shrink-only; new modules born strict
- [ ] New rules adopted via report-triage-promote, never red-by-default
- [ ] Recurring review findings checked against the custom-rule backlog
- [ ] Analyzers exit clean on the touched tree

## Validation
COMMAND evidence: analyzer runs clean (or ratchet-scoped) on the tree; the
parity proof — the CI job invoking the identical target; suppression-count
report for the touched modules attached when tightening.

## Review
Judgment checks: does any selected rule family fight the codebase's
documented idiom (PY rules yield to recorded project convention)? Are
suppressions clustering somewhere that wants a design fix instead? Is the
ratchet list actually shrinking release-over-release?

## Failure modes
- Tool fatigue (devs stop reading output) → too much noise promoted too
  fast; retreat to triage protocol, re-promote gradually.
- Version drift between local and CI analyzers → pin analyzer versions in
  dev deps (REPO-7); "works locally" must mean the same binary.
- Generated-code exclusions swallowing hand-written files → exclusion
  globs reviewed with the same care as the rules.
- The ratchet stalls (list frozen forever) → each entry carries its
  tracking issue; stale entries escalate as debt findings, not wallpaper.
