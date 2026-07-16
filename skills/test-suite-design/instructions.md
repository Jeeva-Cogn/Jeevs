# Test Suite Design

## Purpose
Design suites people believe: weighted like the risk, deterministic by
construction, fast enough to run always, with fixtures that stay minimal
and an E2E set that covers the journeys that matter.

## Scope
In: suite architecture (the ladder), fixture/builder design, determinism
enforcement, runtime budgets, the critical-journey E2E set, flake policy.
Out: contract conformance suites (contract-testing), analysis gates
(static-analysis-policy), the tests each feature writes (this skill sets
the structure they land in).

## Standards
Binding rules: TEST-1..10 (`knowledge/standards/testing-standards.md`);
Article IV/IX (`knowledge/dna/engineering-constitution.md`); TEST-6's
real-database rule; the pyramid is a design, inverted is a finding.

## Patterns
- **Three tiers with declared budgets** (TEST-1/10): unit (pure logic,
  seconds locally, always run), integration (real DB via container
  fixtures, real HTTP surface via app factory, tens of seconds in CI),
  E2E (the critical journeys only — login, the money path — minutes,
  gating release not every save).
- **Builders over fixture worlds** (TEST-8): `make_invoice(status="paid")`
  with explicit relevant fields; a shared mega-fixture everyone inherits
  and fears is the suite's death by coupling.
- **Determinism by injection** (TEST-5): clock, uuid, random seeded or
  injected; network absent at unit tier (fakes at owned seams — TEST-6);
  time-based waits replaced by condition polling with deadlines.
- **The flake protocol**: a flaky test is quarantined *today* (skipped with
  a tracked issue) and fixed or deleted within the sprint-equivalent — a
  suite people retry is a suite nobody believes, and it poisons Article I
  evidence.
- **Name the scenario and the expectation** (TEST-7):
  `test_charge_beyond_limit_raises_and_leaves_budget_unspent` — a failure
  diagnoses from the name.
- **Coverage as flashlight** (TEST-9): diff-coverage on new logic reviewed
  for untested *risk*; the number is never a target.

## Anti-patterns
- Inverted pyramid (E2E-heavy) shipped as a design (TEST-1).
- Mocks asserting mocks — all-fake tests proving nothing (TEST-6).
- Order-dependent tests sharing module state.
- `sleep(2)` synchronization — the flake factory (TEST-5).
- Testing private functions — the design wants restructuring, not the
  test (TEST-2).
- Assertion-free "smoke" tests padding the count.

## Templates
```
tests/
├── conftest.py          # builders + engine/app fixtures only
├── unit/                # pure logic; no IO, no fixtures beyond builders
├── integration/
│   ├── conftest.py      # postgres container, app factory, per-test rollback
│   └── test_invoices_http.py
└── e2e/                 # the journeys; tagged, run on merge + release
```
Per-test-database pattern: session-scoped container, function-scoped
transaction rolled back — isolation without per-test schema cost.
Runtime budget file: unit ≤ 10s local, integration ≤ 3m CI, full ≤ 8m; CI
fails the budget like any perf budget (PERF-2 applied to the suite).

## Checklist
- [ ] Tiers separated and independently runnable; budgets declared
- [ ] Real database at integration tier; HTTP tests through the factory
- [ ] Builders minimal; no shared mutable fixture world
- [ ] Zero time-based waits; injected clock/ids
- [ ] Flake quarantine protocol wired (marker + tracking)
- [ ] E2E = the critical journey list, nothing speculative
- [ ] Suite green twice consecutively (the determinism check)

## Validation
COMMAND/TEST_REPORT evidence: the full suite green *twice* with runtimes
captured against the budgets; the tier split demonstrated (`-m unit`
seconds-fast); diff-coverage report attached for the change that landed
the suite.

## Review
Judgment checks: pick three tests — would each fail if the behavior broke
(mutate mentally)? Does any test know implementation details a refactor
would break (TEST-2)? What's the slowest 5% and is it buying risk coverage
proportional to its cost?

## Failure modes
- Suite rot (slowly slower, occasionally red) → budgets + flake protocol
  are the immune system; enforce, don't tolerate.
- Coverage theater under a target → remove the target, review diff
  coverage for risk (TEST-9).
- Integration tier passing on SQLite lies → TEST-6; the container fixture
  is not optional infrastructure.
- E2E sprawl → every E2E addition names the journey and retires a weaker
  one or justifies growth against the runtime budget.
