# Access Control Implementation

## Purpose
Enforce what authenticated callers may do: this caller, this action, this
object — decided server-side on every request, denied by default. Closes
the gap where most real-world authorization fails: object-level checks.

## Scope
In: permission models, role design, object-ownership checks, policy
enforcement points, 403/404 masking policy, authz test suites.
Out: identity (auth-flow-implementation), admin UI for role management
(product feature), infrastructure IAM (platform concern).

## Standards
Binding rules: SEC-8, SEC-6 (`knowledge/standards/security-standards.md`);
API-7 401-vs-403 semantics (`knowledge/standards/fastapi-standards.md`);
deny-by-default is the posture, not a preference
(`knowledge/dna/engineering-dna.md` §11).

## Patterns
- **One decision function, called everywhere**:
  `authorize(ctx: AuthContext, action: str, resource: Resource) -> None`
  raising `Forbidden` — a single enforcement point that handlers *must*
  call, greppable in review. Dotted action names (`invoice.read`,
  `invoice.void`) form a closed catalog.
- **Object-level before field-level**: fetch the resource, check ownership/
  tenancy against `ctx`, *then* apply role logic. Role checks without an
  object check are the IDOR gap (SEC-8).
- **Roles map to permission sets, code checks permissions**: handlers ask
  `invoice.void`, never `is_admin` — role redefinition then touches one
  table, not every call site.
- **Masking policy decided once**: unauthorized access to an object the
  caller shouldn't know exists → 404; to a known-visible object → 403.
  Record the ruling per resource; apply uniformly.
- **Tenancy as a query predicate, not a filter afterthought**: repository
  methods take the tenant from AuthContext and bake it into the WHERE —
  unscoped queries don't exist to forget.

## Anti-patterns
- Authorization in the UI ("the button is hidden") — SEC-8 explicitly.
- Checks scattered as ad hoc `if` per handler — unauditable; use the one
  decision function.
- `GET /invoices/{id}` fetching by primary key with no ownership predicate
  — the canonical IDOR.
- Allow-by-default routes ("we'll protect it later").
- Conflating 401 and 403 — unauthenticated vs unauthorized are different
  facts with different fixes.

## Templates
```python
@router.post("/invoices/{invoice_id}/void", response_model=InvoiceRead)
async def void_invoice(
    invoice_id: int,
    ctx: AuthContext = Depends(require_authenticated),
    repo: InvoiceRepository = Depends(get_invoice_repo),
) -> InvoiceRead:
    invoice = await repo.get_for_tenant(ctx.tenant_id, invoice_id)  # 404 path
    authorize(ctx, "invoice.void", invoice)                          # 403 path
    return InvoiceRead.model_validate(await repo.void(invoice))
```
The authz test matrix per resource: {owner, same-tenant non-owner,
other-tenant, role-below, unauthenticated} × {read, write, privileged
action} — every cell asserted.

## Checklist
- [ ] Closed action catalog; every handler calls the decision function
- [ ] Object-level check precedes role logic on every object route
- [ ] Tenancy in repository predicates, not post-filters
- [ ] Masking ruling recorded and uniform (403 vs 404)
- [ ] Denial matrix tests per resource (the forbidden cells are the point)
- [ ] New endpoints deny until explicitly granted

## Validation
Probe evidence (api-endpoint gate): cross-tenant access → 404/403 per the
ruling; role-exceeding action → 403; the full denial matrix green in the
suite. A grep proves no object route lacks the decision-function call.

## Review
Judgment checks: pick three resources and try to reach them as the wrong
principal on paper — does any path skip the funnel (background jobs,
websockets, admin scripts)? Do error responses leak existence where the
masking ruling says they must not?

## Failure modes
- New endpoint shipped unprotected → the deny-by-default seam was optional;
  make `require_authenticated` + authorize structural in the router setup.
- Permission sprawl (roles × features matrix unmaintainable) → collapse to
  permission sets; roles become named bundles again.
- Authz logic duplicated in queries and handlers disagreeing → the
  repository predicate is the truth; handler checks call the same source.
- Batch/export paths bypass tenancy → every read path goes through scoped
  repository methods, including the "quick" internal ones.
