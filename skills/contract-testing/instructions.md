# Contract Testing

## Purpose
Prove — on every build — that implementations match their published
contracts in both directions: the service does what the OpenAPI document
promises, and the document describes what the service does.

## Scope
In: schema conformance suites, both-direction drift detection,
error-envelope conformance, N-1 compatibility checks across versions.
Out: designing the contract (api-contract-design), general suite
architecture (test-suite-design — this plugs into its integration tier),
load characteristics (load-testing).

## Standards
Binding rules: API-4/7 (`knowledge/standards/fastapi-standards.md`);
MIG-8/9 (`knowledge/standards/migration-standards.md`); TEST-1 tier
placement (`knowledge/standards/testing-standards.md`); Article I — the
conformance run is the evidence.

## Patterns
- **The contract document is the fixture**: load the *designed* OpenAPI
  file (not the app-generated one) and validate real responses against its
  schemas — testing app-generated-spec against app behavior is circular
  and catches nothing.
- **Spec-to-implementation direction**: for every path+method+status in
  the document, a test drives the app (factory + httpx) into producing it
  and validates the body against the referenced schema — including every
  declared error (the 401/403/404/409/422 cells, not just 200).
- **Implementation-to-spec direction**: diff the app's generated OpenAPI
  against the designed document; any route/field/status present in the app
  but absent from the design fails — undocumented surface is drift too.
- **Envelope conformance as one parametrized test**: every error response
  across the API validates against the single error schema with a stable
  `code` (API-7); this one test kills a whole defect class.
- **N-1 compatibility during windows** (MIG-8/9): pin the previous
  published contract version in the repo; run the spec-to-implementation
  suite for still-supported old versions until their sunset date — removal
  of the pin is the sunset's code artifact.
- **Consumer-driven cases for internal boundaries**: where two of our
  services meet, the consumer contributes named request/response cases the
  provider's CI runs — the consumer's expectations, executably.

## Anti-patterns
- Validating generated-spec against the same app that generated it.
- Conformance only for 200s — error drift is where clients break silently.
- Skipping fields ("additionalProperties: true" everywhere) — a schema
  that accepts anything proves nothing; contracts enumerate.
- Hand-maintained example responses drifting from both spec and app —
  responses come from driving the real app.
- Treating a red conformance run as "the test is stale" by default — it's
  a contract violation until shown otherwise; fixing the test means the
  *contract* changed, which has its own process (MIG-8).

## Templates
```python
SPEC = load_openapi(Path("contracts/invoice-api.v1.yaml"))   # designed doc

@pytest.mark.parametrize("case", conformance_cases(SPEC))     # path×method×status
async def test_conformance(case, client):
    response = await case.drive(client)          # scripted inputs per case
    assert response.status_code == case.status
    case.validate_body(response.json())          # jsonschema against the spec

async def test_no_undocumented_surface(app):
    generated = app.openapi()
    assert undocumented_operations(generated, SPEC) == []
```
Case scripting lives beside the contract: each declared error names the
input that produces it (missing auth, foreign id, stale version...), which
doubles as executable documentation of the API's failure behavior.

## Checklist
- [ ] Designed contract file is the single fixture source
- [ ] Every path×method×declared-status has a driving case
- [ ] Error envelope validated uniformly across all failures
- [ ] Undocumented-surface diff test present
- [ ] N-1 contract pinned and exercised through its sunset
- [ ] Suite wired into CI as a required check (REPO-8)

## Validation
TEST_REPORT + HTTP evidence: the conformance run enumerating cases per
route, captured for the api-endpoint gate; the undocumented-surface diff
clean; for windows, the N-1 run listed separately.

## Review
Judgment checks: are the driving inputs realistic or minimal-to-pass? Does
any schema use permissive types (`object`, free `string`) where the domain
is closed? When this suite fails, does the failure name the route, status,
and JSON-pointer — is it diagnosable at 3 a.m.?

## Failure modes
- Both spec and app changed together, suite green, consumers broken → the
  designed contract changed without the versioning process; conformance
  can't catch governance bypass — the contract file's own review gate must.
- Combinatorial case explosion → parametrize by declared statuses only;
  property-style input fuzzing belongs to the security/testing suites.
- Flaky conformance from stateful cases → each case seeds its own data via
  builders; conformance shares the determinism rules (TEST-5).
- N-1 suite forgotten after sunset → the pin removal is a scheduled task in
  the deprecation plan, tracked from the contract's sunset date.
