# Async Task Discipline

## Purpose
Apply structured concurrency in asyncio so that no loop blocks, no task is
orphaned, and no failure is invisible. The event loop is a shared resource;
one blocking call taxes every request on the worker.

## Scope
In: task lifecycles, cancellation, timeouts, blocking-call elimination,
producer/consumer backpressure, async testing patterns.
Out: HTTP-layer async rules (fastapi-service-scaffold applies them),
cross-service resilience policy (resilience-patterns), threading beyond
executor offload.

## Standards
Binding rules: PY-8/9 (`knowledge/standards/python-standards.md`); API-8
(`knowledge/standards/fastapi-standards.md`); DNA §8 failure design
(`knowledge/dna/engineering-dna.md`).

## Patterns
- **TaskGroup as the default spawn** (3.11+): children are awaited, failures
  propagate as `ExceptionGroup`, cancellation is scoped:
  ```python
  async with asyncio.TaskGroup() as tg:
      for job in jobs:
          tg.create_task(process(job))
  ```
- **Timeout at every external await**: `async with asyncio.timeout(s):`
  around network/DB/subprocess awaits; the timeout value comes from
  settings, not a literal.
- **Blocking work off the loop**: sync IO/CPU via
  `await asyncio.to_thread(fn, ...)`; subprocesses via
  `asyncio.create_subprocess_exec` (argument vector, per SEC-5).
- **Guarded fire-and-forget** where a background task is genuinely wanted:
  keep a reference, attach a done-callback that logs exceptions — an
  unreferenced task can be garbage-collected mid-flight and its exception
  lost (PY-9).
- **Backpressure via bounded queues**: `asyncio.Queue(maxsize=n)` so
  producers await instead of ballooning memory; drain-and-cancel on
  shutdown with `queue.join()` before cancelling consumers.
- **Cancellation hygiene**: never swallow `CancelledError`; cleanup in
  `finally`; re-raise after cleanup.

## Anti-patterns
- `time.sleep`, `requests`, `subprocess.run`, or heavy CPU inside a
  coroutine (PY-8) — the review tell: an `async def` with no `await`.
- `asyncio.create_task` with no reference and no error callback.
- `asyncio.gather(...)` without `return_exceptions` handling strategy —
  first failure cancels siblings silently unless that is the design.
- Locks held across awaits that call external systems — latency becomes
  serialization.
- Loop-global state mutated by concurrent tasks without a lock or a
  single-writer design.

## Templates
```python
async def supervised(coro: Coroutine, *, name: str) -> asyncio.Task:
    task = asyncio.create_task(coro, name=name)
    def _log_failure(t: asyncio.Task) -> None:
        if not t.cancelled() and t.exception():
            logger.error("task %s failed", name, exc_info=t.exception())
    task.add_done_callback(_log_failure)
    return task
```
Diagnosis: reproduce the hang under `PYTHONASYNCIODEBUG=1` (slow-callback
warnings name the blocker); `asyncio.all_tasks()` snapshot at the stall
shows what is stuck where.

## Checklist
- [ ] Every spawn inside a TaskGroup, or supervised with a crash log
- [ ] Every external await under an explicit timeout
- [ ] No sync IO/CPU on the loop in touched paths (grep + debug mode)
- [ ] Queues bounded; shutdown drains before cancelling
- [ ] `CancelledError` re-raised after cleanup, never absorbed
- [ ] Tests reproduce the defect before the fix (TEST-3)

## Validation
The reproducing test (hang → timeout assertion, lost exception → captured
log) fails on the old code and passes on the new; suite green as
TEST_REPORT evidence. For latency work: before/after timing under
`PYTHONASYNCIODEBUG=1` with zero slow-callback warnings after.

## Review
Judgment checks: for each spawned task — who awaits it, who sees its
exception, what cancels it, what happens at shutdown? Any await inside a
lock that can take unbounded time? Is concurrency bounded everywhere input
size is unbounded (PERF-5)?

## Failure modes
- Intermittent "everything is slow" → one blocking call on the loop;
  debug-mode warnings find it faster than profiling.
- Lost exceptions discovered days later → unsupervised task; the
  `supervised` template is the floor.
- Shutdown hangs → consumer awaiting a queue that will never fill; close
  with sentinels or cancel after `join()`.
- Deadlock between two coroutines holding two locks → lock ordering rule,
  or collapse to a single owner task.
