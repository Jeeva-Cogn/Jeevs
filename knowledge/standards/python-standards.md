---
domain: python
authority: 0.9
---

# Python Standards

Rules for all Python code. Baseline: Python **3.11+**, `ruff` (format +
lint), `mypy --strict`, `pytest`. Rule ids: `PY-n`. These implement the
coding philosophy for Python; the tooling that enforces the mechanical ones
is committed per REPO-6.

## Project shape

- **PY-1 — `pyproject.toml` is the single project file:** metadata,
  dependencies (bounded ranges per REPO-7), and all tool configuration.
  No `setup.py`, `requirements.txt` (except lockfile exports for deploy),
  or scattered tool RC files.
- **PY-2 — Packages over scripts.** Code lives in an importable package
  with explicit `__init__.py` re-exports defining the public API; external
  code imports the package surface, never internal modules. Entry points
  are declared, not `python somefile.py`.

## Typing

- **PY-3 — Full annotations on every public signature; `mypy --strict`
  clean.** `Any` at a boundary is a design smell requiring a comment
  stating why the type genuinely cannot be known (parsing untyped
  ecosystems is the usual honest answer — and the `Any` dies at the parse).
- **PY-4 — Model the domain in types:** frozen `dataclass`es (`slots=True`)
  for values, `StrEnum`/`IntEnum` for closed sets, `Protocol` for seams,
  `NewType`/literal types where confusion is dangerous. Pydantic exactly at
  external-input boundaries (config, manifests, API bodies) with
  `extra="forbid"` — the interior receives validated types and trusts them.
- **PY-5 — Modern syntax:** `X | None` over `Optional[X]`, builtin
  generics (`list[str]`), `match` where it beats `if` chains, f-strings
  everywhere except logging calls (use `%s` lazy formatting there).

## Errors and resources

- **PY-6 — Exceptions are typed, narrow, and chained.** Raise the most
  specific class (define domain exceptions inheriting a package base);
  catch only what is handled *here*; always `raise ... from exc` when
  translating. Bare `except:` and `except Exception` outside top-level
  isolation boundaries (event loops, worker crash guards) fail review.
- **PY-7 — Every resource has a context manager**, every temporary state a
  `finally` or `contextlib` guard. A file/connection/lock acquired without
  a scoped release is a defect even when the happy path releases it.

## Async

- **PY-8 — Never block the loop.** No sync IO, `time.sleep`, `subprocess.
  run`, or CPU-bound work in a coroutine — use the async equivalent or push
  to `asyncio.to_thread`/executors. The symptom to hunt in review: an
  `async def` whose body contains no `await`.
- **PY-9 — Structured concurrency:** spawn tasks in a `TaskGroup` (or track
  and await them explicitly); a fire-and-forget task without a
  crash-logging wrapper is an invisible failure waiting to be one.
  Timeouts (`asyncio.timeout`) at every external await.

## Idioms and hygiene

- **PY-10 — Imports:** absolute, top-of-file, no wildcards, no side
  effects at import time (module import must be free — no IO, no network,
  no config reads). Deferred imports only to break cycles, with a comment.
- **PY-11 — Mutable defaults, shadowed builtins, and `is` misuse** are the
  eternal three: `field(default_factory=...)` / `None` sentinels; never
  name things `list`, `type`, `id` (NAME-1 exception ends at builtins);
  `is` only for `None`/singletons/enums.
- **PY-12 — Logging, not printing:** module-level
  `logger = logging.getLogger(__name__)`; no `print` outside CLIs' actual
  UX. Log records carry ids and quantities, not prose paragraphs; never
  secrets or PII (SEC rules).
- **PY-13 — Docstrings state contract, not implementation:** what it does,
  args that aren't obvious, raises, and any invariant the caller must hold.
  Public modules/classes/functions get them; a docstring restating the
  signature is noise (see documentation standards).

Testing rules live in `testing-standards.md`; performance rules in
`performance-standards.md`. Where a rule here conflicts with a project's
established idiom, PY rules yield to *documented* project convention —
consistency within a codebase outranks house style (but the divergence gets
recorded).
