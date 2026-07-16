---
domain: software-engineering
authority: 0.9
---

# Testing Standards

Tests are the executable form of Article I: recorded evidence that behavior
matches claims. Rule ids: `TEST-n`. The `code-change` gate consumes the
evidence these rules produce.

## What gets tested

- **TEST-1 — The ladder, weighted by speed:** many fast unit tests on
  domain logic; integration tests where components genuinely meet (real
  DB via test containers/fixtures, real HTTP surface per API-13, widget
  tests per FLT-11); few end-to-end tests on the critical journeys only.
  Inverted pyramids — E2E-heavy suites — are slow, flaky, and fail review
  as a design.
- **TEST-2 — Behavior changes carry tests; the tests assert behavior,
  not implementation** (Constitution Article IV). Test through the public
  surface; a suite that breaks on a pure refactor was testing the wrong
  thing. Private-function tests are a smell that the function wants to be
  public or the design wants splitting.
- **TEST-3 — Every bug fix starts with the failing test** that reproduces
  it — written first, watched failing, then fixed. A fix without its
  regression test is a fix scheduled to regress.
- **TEST-4 — The unhappy paths are the point:** empty/null/boundary
  inputs, authz denials, dependency failures (timeouts, malformed
  responses), concurrent access where it's possible, the four UI states
  (FLT-7), each declared API error (API-13). Happy-path-only coverage is
  coverage theater.

## How tests are built

- **TEST-5 — Deterministic or deleted.** No real time (`sleep`-based
  waits), no real network, no shared mutable state between tests, no
  order dependence; clock/UUID/random injected or frozen. A flaky test is
  a red-build condition: fix it or delete it *today* — a suite people
  retry is a suite nobody believes (and it poisons Article I evidence).
- **TEST-6 — Mock at boundaries you own the contract of; fake what you
  can; never mock what you're testing.** Third-party SaaS: mock/fake at
  your adapter seam. The database: prefer a real one in integration tests
  over a mock that encodes your own assumptions back at you. A test that
  is all mocks asserts nothing about reality.
- **TEST-7 — Test names state the scenario and expectation:**
  `test_charge_beyond_limit_raises_and_leaves_budget_unspent` — a failing
  name should diagnose without opening the file. Arrange-act-assert with
  one behavior per test; multi-assert grab-bags hide which claim died.
- **TEST-8 — Fixtures are minimal and local:** builders/factories with
  explicit relevant fields (`make_budget(limit=1000)`), not a giant shared
  fixture world every test inherits and fears touching. Fixture coupling
  is how suites become unmaintainable.

## Coverage and CI

- **TEST-9 — Coverage is a flashlight, not a target.** It's reviewed to
  find *untested risk* (new logic at 0% is an ERROR finding); it is never
  a number to hit — chasing a percentage produces assertion-free tests
  that satisfy the metric and nothing else. New/changed code is held to
  "meaningfully exercised", judged in review, with the diff-coverage
  report as supporting evidence.
- **TEST-10 — The suite is fast enough to run always:** unit tier in
  seconds locally, full tier in CI on every PR (REPO-8), and the whole
  suite green is the merge floor (Article IX). A slow suite gets
  engineering attention like any performance budget breach — split tiers,
  parallelize, fix the fixtures — because a suite people skip is a suite
  that doesn't exist.
