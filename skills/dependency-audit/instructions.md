# Dependency Audit

## Purpose
Keep the supply chain deliberate: vet every addition, respond to advisories
with dispositions rather than dread, keep licenses compatible, and keep
versions bounded so upgrades are choices, not surprises.

## Scope
In: new-dependency vetting, advisory scanning and response, license
compliance, version-bound and lockfile policy, transitive-risk review.
Out: the decision to build-vs-buy (decision framework, Type by impact),
runtime resilience to a dependency's failure (resilience-patterns).

## Standards
Binding rules: REPO-7 (`knowledge/standards/repository-standards.md`);
SEC-11 (`knowledge/standards/security-standards.md`); Constitution
Articles VIII and IX; REPO-11 licenses
(`knowledge/dna/engineering-constitution.md`, repository standards).

## Patterns
- **The vetting record rides the PR** (REPO-7): what it's for, why not the
  stdlib or an existing dependency, license, maintenance signal (release
  cadence, issue responsiveness, bus factor), and the removal story. A
  dependency without a written exit is a lock-in decision made by
  accident.
- **Bounded ranges + lockfile**: compatible-range bounds (`>=1.4,<2`)
  in project metadata, exact resolution in the lockfile where the
  ecosystem provides one — reproducible builds *and* deliberate upgrades.
  Unbounded (`*`) and pinned-forever both fail review.
- **Advisory protocol** (SEC-11): scans (pip-audit/OSV-class, plus
  platform alerts) run in CI on every PR *and* on schedule (main moves
  even when PRs don't). Each finding gets a disposition: patched /
  mitigated (with the control named) / not-exploitable-here (with the
  reasoning) — "seen" is not a disposition. Known-exploited in production
  = red-build condition, feature work halts (Article IX).
- **Transitive eyes**: review the resolved tree on additions (`pip
  install --dry-run --report`-class output); a small direct dep dragging a
  large or unmaintained subtree inherits the subtree's risk in the vetting.
- **License gate at entry** (REPO-11): allowed-license list per repo
  (permissive by default; copyleft rulings recorded per case); unlicensed
  code does not enter, full stop.
- **Upgrade cadence as hygiene**: scheduled minor/patch upgrades in small
  PRs (the suite is the safety net) beat heroic annual migrations —
  MIG-10's incremental rule applied to the supply chain.

## Anti-patterns
- Adding a dependency to avoid writing ten testable lines
  (coding-philosophy's trade, refused).
- Advisory fatigue: auto-dismissing scanner output — dispositions or it
  didn't happen.
- Pinning everything forever "for stability" — you're running last year's
  CVEs by policy.
- Vendoring without recording provenance/version — an unupgradeable fork
  in disguise.
- Trusting stars over maintenance signals — popularity is not
  responsiveness.

## Templates
Vetting record (PR description block):
```
dependency: httpx >=0.27,<1
purpose: async HTTP client for provider integration (requests is sync-only)
alternatives: aiohttp (heavier surface, we need client only); stdlib (no)
license: BSD-3-Clause — allowed
maintenance: active (releases quarterly, issues triaged, multiple maintainers)
transitives: +4 packages, all already present or trivial   [tree excerpt]
exit: thin wrapper at the client seam; swap cost ~1 module
```
Disposition record: `GHSA-xxxx (urllib3): not exploitable — we never use
the affected proxy path; mitigation: bump scheduled next cadence anyway.`

## Checklist
- [ ] Vetting record complete on every addition (purpose→exit)
- [ ] Bounds + lockfile posture correct for the ecosystem
- [ ] Scan wired in CI and on schedule; zero undispositioned findings
- [ ] License verified against the repo's allowed list
- [ ] Transitive tree reviewed on additions
- [ ] Known-exploited protocol understood: red build, halt, fix

## Validation
COMMAND evidence: the audit run clean or with every finding's disposition
attached; the license check output; for additions, the resolved-tree
excerpt in the vetting record.

## Review
Judgment checks: is the dependency load-bearing enough that its
disappearance is an incident (then the exit story gets real scrutiny)?
Do the maintenance signals hold for the *transitives* doing the actual
work? Is any disposition "not exploitable" resting on an assumption a
refactor could silently break — should it be a mitigation instead?

## Failure modes
- The abandoned load-bearing dep discovered at CVE time → maintenance
  signals are re-checked at upgrade cadence, not just entry.
- Lockfile drift between environments → the lockfile is the build input
  (REL-4); rebuilds resolve from it, never afresh.
- License incompatibility found post-ship → the entry gate exists because
  exit costs 100×; audit the tree now if the gate is new.
- Disposition rot (mitigations whose control was refactored away) →
  dispositions reference the control by name; the control's removal greps
  back to them.
