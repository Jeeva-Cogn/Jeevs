# SQLAlchemy Data Access

## Purpose
Use SQLAlchemy 2.x correctly in async Python services: explicit unit-of-work
sessions, no implicit IO at attribute access, and a repository seam the
domain can be tested against.

## Scope
In: engine/session lifecycle, transaction discipline, loading strategies,
repository design, integration-test setup against real PostgreSQL.
Out: schema design (relational-schema-design), query tuning
(query-optimization), migrations (schema-migration).

## Standards
Binding rules: DB-5..7 (`knowledge/standards/database-standards.md`);
PY-7/8 resource and async rules (`knowledge/standards/python-standards.md`);
API-9 yield-dependency wiring (`knowledge/standards/fastapi-standards.md`);
TEST-6 real-database integration testing
(`knowledge/standards/testing-standards.md`).

## Patterns
- **2.x style only**: `select(Invoice).where(...)` with
  `session.execute(...)`; declarative models via `Mapped[]` /
  `mapped_column()`. No legacy `Query` API in new code.
- **One session per unit of work** (DB-6): `async_sessionmaker(engine,
  expire_on_commit=False)`; in FastAPI, a `yield` dependency opens the
  session, commits on success, rolls back on exception — services never
  commit.
- **Eager loading is explicit**: `selectinload()` for collections,
  `joinedload()` for to-one; in async, lazy loading raises by design —
  treat `MissingGreenlet` as the contract telling you a load path was
  undeclared (DB-7).
- **Repository seam**: repositories take the session, expose intent-named
  methods (`get_for_tenant`, `list_issued_since`), return domain-mapped
  objects; ORM entities do not cross the service boundary.
- **Bound parameters always** (DB-5): SQLAlchemy expressions or
  `text("... :param")` with bound values — never interpolated SQL.

## Anti-patterns
- Session-per-application or session shared across concurrent tasks — a
  session is not thread- or task-safe.
- `expire_on_commit=True` in async services — every post-commit attribute
  read becomes surprise IO.
- Transactions spanning user think-time or external calls (DB-6).
- N+1 via relationship access in loops — batch with `selectinload` (the
  query-optimization skill owns the diagnosis discipline).
- Catching `IntegrityError` to "check" uniqueness instead of designing the
  constraint interaction (still fine to catch for translation to a domain
  conflict error — that is the pattern).

## Templates
```python
engine = create_async_engine(settings.db.dsn, pool_size=settings.db.pool_size)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)

async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise

class InvoiceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_for_tenant(self, tenant_id: int, invoice_id: int) -> Invoice | None:
        stmt = (
            select(Invoice)
            .where(Invoice.tenant_id == tenant_id, Invoice.invoice_id == invoice_id)
            .options(selectinload(Invoice.lines))
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()
```

## Checklist
- [ ] 2.x select/Mapped style throughout; no legacy Query
- [ ] Session lifecycle owned by the yield dependency; services never commit
- [ ] Every relationship traversal has a declared loading strategy
- [ ] Repositories scope tenancy in the WHERE (SEC-8 predicate rule)
- [ ] Zero interpolated SQL (grep for f-string + text)
- [ ] Integration tests run against real PostgreSQL, transaction-rolled per test

## Validation
Integration suite against a real PostgreSQL (container/fixture) green as
TEST_REPORT evidence; `echo=True` capture on the hot paths shows the
expected statement count (the N+1 check made concrete).

## Review
Judgment checks: who owns the transaction for each entry point — exactly
one owner? Any ORM entity leaking past the repository? Any await between
acquiring the session and using it that could hold the pool slot through an
external call?

## Failure modes
- `MissingGreenlet` in production → an undeclared lazy load; declare the
  strategy, don't wrap in a sync shim.
- Pool exhaustion under load → sessions held across external awaits or
  leaked on error paths; the yield-dependency template prevents both.
- Stale reads after commit → `expire_on_commit` misconfigured for the
  access pattern; decide staleness policy deliberately.
- Tests green on SQLite, broken on PostgreSQL → TEST-6: integration tests
  run on the real engine, no exceptions.
