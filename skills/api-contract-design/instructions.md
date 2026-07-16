# API Contract Design

## Purpose
Design a versioned REST contract that consumers can build against for years,
before any implementation exists. The contract is the promise; implementation
conforms to it, never the reverse.

## Scope
In: resource modeling, URI design, request/response schemas, pagination,
filtering, the error envelope, versioning and deprecation planning.
Out: implementation (fastapi-service-scaffold), conformance proof
(contract-testing), schema of the database (relational-schema-design — the
API shape is not the table shape).

## Standards
Binding rules: API-4..7, API-10 (`knowledge/standards/fastapi-standards.md`);
MIG-8/9 (`knowledge/standards/migration-standards.md`); NAME-2/7 casing table
(`knowledge/standards/naming-standards.md`); breaking changes are Type 1
decisions (`knowledge/dna/decision-framework.md`).

## Patterns
- **Resource nouns, plural collections, kebab-case paths**:
  `/api/v1/token-budgets/{budget_id}`. Verbs only for genuine actions that
  are not CRUD (`/api/v1/releases/{id}/promote`), and each such action is a
  POST with an explicit rationale in the contract.
- **Envelope-free success, uniform error envelope**: success returns the
  resource directly; every error returns
  `{"error": {"code", "message", "detail?", "correlation_id"}}` with a
  machine-stable `code` string per failure kind.
- **Cursor pagination as the default**: `?limit=<n>&cursor=<opaque>` →
  `{"items": [...], "next_cursor": "..." | null}`. Offset pagination only
  where jump-to-page is a real requirement, and then with a server-side max
  limit stated in the schema.
- **Sparse updates via PATCH with explicit semantics**: document
  null-vs-absent handling per field; if the distinction matters, model it
  (e.g. wrapper objects), never leave it to reader guesswork.
- **Deprecation plan attached to every breaking change**: new version path,
  `Deprecation`/`Sunset` headers on the old one, dated window sized to
  consumer reality (MIG-8).

## Anti-patterns
- Mirroring database tables as API resources — the contract models the
  *consumer's* domain, not storage.
- `200 OK` with an error in the body; status codes are the first field of
  the contract (API-7 semantics).
- Unbounded collections (no limit ceiling) — an availability bug in schema
  form (API-10, PERF-5).
- Breaking a published field's type/meaning in place, ever (MIG-8).
- Stringly-typed enums without the closed value list in the schema.

## Templates
Skeleton for a new resource in the OpenAPI document:
```yaml
paths:
  /api/v1/invoices:
    get:
      operationId: listInvoices
      parameters:
        - {name: limit, in: query, schema: {type: integer, maximum: 100, default: 25}}
        - {name: cursor, in: query, schema: {type: string}}
      responses:
        "200": {$ref: "#/components/responses/InvoicePage"}
        "401": {$ref: "#/components/responses/Error"}
    post:
      operationId: createInvoice
      requestBody: {$ref: "#/components/requestBodies/InvoiceCreate"}
      responses:
        "201": {$ref: "#/components/responses/Invoice"}
        "409": {$ref: "#/components/responses/Error"}
        "422": {$ref: "#/components/responses/Error"}
```
Error envelope schema is defined once under `components` and referenced by
every error response — never redeclared per endpoint.

## Checklist
- [ ] Every endpoint declares success shape and every error it can return
- [ ] Field names follow the JSON casing rule (snake_case, NAME table)
- [ ] Collections carry limit ceiling + cursor semantics
- [ ] Error codes are stable strings, enumerated in the contract
- [ ] Version prefix present from the first release (API-6)
- [ ] Breaking-change check run against the previous published version
- [ ] Deprecation plan (headers, window, date) attached when breaking

## Validation
The contract document parses as valid OpenAPI (3.0+): run a validator over
the file and capture the clean exit as COMMAND/FILE evidence. Every declared
error response resolves to the shared envelope schema. Diff against the
previous published contract classifies every change compatible/breaking.

## Review
Judgment checks beyond the validator: does the resource model match how
consumers think (not how storage works)? Are the error codes actionable to a
caller? Is anything exposed that SEC-6 output filtering would want removed?
Would you accept this contract as a paying consumer?

## Failure modes
- Contract drifts after implementation starts → design was not settled;
  route changes back through this skill, version the diff.
- Consumers depend on undocumented behavior → the contract was incomplete;
  document reality first, then deprecate deliberately.
- Version sprawl (v1/v2/v3 alive) → deprecation windows were unenforced;
  set sunset dates and monitor usage down before retiring.
- Pagination added after launch → breaking change that limit ceilings from
  day one would have avoided.
