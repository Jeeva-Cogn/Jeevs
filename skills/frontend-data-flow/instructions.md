# Frontend Data Flow

## Purpose
Architect how data moves through a TypeScript web client: server truth
cached honestly, client state minimal, every remote interaction rendering
its four states, and API types parsed once at the boundary.

## Scope
In: client-vs-server state separation, fetch/mutation flows, cache
invalidation strategy, optimistic updates, form state, boundary typing.
Out: visual components (design-system-construction), the API contract
itself (api-contract-design — consumed here), authentication flows (the
client consumes tokens; auth-flow-implementation owns issuing them).

## Standards
Binding rules: the four-state rule (Article X via FLT-7, applied to web);
SEC-5 boundary validation applied to *responses* (`knowledge/standards/
security-standards.md`); PY-4's parse-at-the-boundary philosophy in its
TypeScript form (`knowledge/dna/coding-philosophy.md` — types are design).

## Patterns
- **Two kinds of state, two owners**: *server cache* (fetched data — owned
  by a query/cache layer keyed by resource + params, with staleness and
  invalidation rules) and *client state* (UI-local: selection, drafts,
  toggles — owned by component/local stores). Anything derivable from
  either is computed, not stored.
- **Parse, don't cast, at the boundary**: every response passes a runtime
  schema (e.g. zod) producing the domain type; `as ApiResponse` is the
  lie that surfaces three components later. Generated types from the
  OpenAPI contract are the *source* of the schemas, keeping client and
  contract in lockstep.
- **Discriminated-union async state**:
  `{status:"loading"} | {status:"error"; error} | {status:"empty"} |
  {status:"ready"; data}` — the type system forces every consumer to
  handle all four (exhaustive `switch` with `never` check).
- **Mutations invalidate by declared keys**: each mutation lists the query
  keys it invalidates — the invalidation map is written with the mutation,
  the PERF-7 cache rule applied client-side.
- **Optimistic updates with rollback**: snapshot → apply → on error restore
  snapshot and surface the failure; only for mutations whose failure is
  cheap to explain.

## Anti-patterns
- Server data copied into client stores "for convenience" — two sources of
  truth, guaranteed divergence.
- `any`/unchecked `as` on responses — the boundary type lie (SEC-12's
  cousin: the server is external input to the client).
- Fetch-in-effect spaghetti with hand-rolled loading flags per component —
  the async-state union exists to kill this.
- Infinite spinners: an error path that renders loading forever.
- Global state as the default location — locality first; lift only when
  two distant consumers are real.

## Templates
```typescript
const Invoice = z.object({
  invoice_id: z.number(),
  status: z.enum(["draft", "issued", "paid", "void"]),
  amount_minor: z.number().int(),
});
type Invoice = z.infer<typeof Invoice>;

async function fetchInvoice(id: number): Promise<Invoice> {
  const res = await http.get(`/api/v1/invoices/${id}`);
  return Invoice.parse(res.data);          // boundary: parse, never cast
}

type Async<T> =
  | { status: "loading" }
  | { status: "error"; error: AppError }
  | { status: "empty" }
  | { status: "ready"; data: T };
```

## Checklist
- [ ] Server cache and client state separated, each with one owner
- [ ] Every response parsed against a schema derived from the contract
- [ ] Four states typed and rendered per remote interaction
- [ ] Mutation → invalidation map written with each mutation
- [ ] Optimistic paths have rollback and error surfacing
- [ ] No derivable value stored

## Validation
TEST_REPORT evidence: tests per remote interaction cover the four states
(mock the transport, not the parsing); a contract-drift test parses recorded
real responses through the schemas. Type-check clean with no new `any`.

## Review
Judgment checks: for each screen — where does its data live, who
invalidates it, what does the user see during each transition? Is any state
duplicated between cache and store? Does an API field rename break the
build (it should — that's the lockstep working)?

## Failure modes
- UI shows stale data after a mutation → invalidation map incomplete; the
  map is the deliverable, extend it.
- Runtime crash on API change → a cast bypassed the parse; the schema layer
  must be the only door.
- State library sprawl (three paradigms) → one approach per app (FLT-4's
  rule, web edition); consolidate before the next feature.
- Race: slow response A overwrites fresh B → keyed requests with
  cancellation/at-most-one-in-flight per key in the cache layer.
