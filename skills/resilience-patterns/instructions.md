# Resilience Patterns

## Purpose
Design failure behavior explicitly: timeouts on every wait, retries bounded
and idempotent, backpressure with somewhere to go, degradation that keeps
the rest working — verified by inducing the failure, never by assuming it.

## Scope
In: timeout policy, retry design, circuit breaking, backpressure,
graceful degradation, failure-mode review, induced-failure testing.
Out: asyncio mechanics (async-task-discipline provides them), provider-
specific handling (model-integration applies these patterns), incident
response process.

## Standards
Binding rules: API-12 (`knowledge/standards/fastapi-standards.md`); DNA §8
failure-is-designed (`knowledge/dna/engineering-dna.md`); PERF-5 bounded
everything (`knowledge/standards/performance-standards.md`);
architecture-philosophy: design for the failure, not the demo.

## Patterns
- **Timeout budget flows downstream**: the ingress budget (say 10s) is
  divided across the call chain; each hop's timeout < remaining budget,
  so the caller times out *after* its callee — inverted timeouts create
  zombie work and double execution.
- **Retries: bounded, jittered, idempotent-only**: max attempts explicit
  (2–3), exponential backoff with full jitter (synchronized retries are a
  self-inflicted DDoS), and only on operations proven idempotent —
  a retry on a non-idempotent write is a duplication bug with a trigger
  condition. Idempotency keys make writes retryable where the domain
  needs it.
- **Circuit breaker on repeat offenders**: consecutive-failure or
  failure-rate threshold opens the circuit (fail fast, no queue of doomed
  calls); half-open probes readmit traffic gradually. State transitions
  are events (observability-wiring) — a silent breaker is a mystery
  outage.
- **Backpressure has an address**: bounded queues (PERF-5) whose overflow
  behavior is *chosen* — reject-with-429+Retry-After at ingress, shed
  low-priority work, or block the producer — never unbounded buffering,
  which converts overload into an OOM later.
- **Degradation as a designed mode**: for each dependency, the written
  answer to "what still works when X is down?" — cached-if-stale reads,
  disabled enrichment, queued writes — and the mode is *visible*
  (telemetry flag, user messaging where honest).
- **Induce, observe, assert**: every resilience claim gets a test that
  makes the dependency fail (fake raising timeouts, dropped connections,
  slow-not-down latency injection) and asserts the designed behavior —
  slow-not-down is the case that finds inverted timeouts and missing
  breakers.

## Anti-patterns
- Retrying immediately, unbounded, or on 4xx semantics.
- Timeouts only at the edge — interior hops then outlive their caller.
- Catch-all exception handlers that convert failures into 200-shaped lies.
- "Resilience" via one giant try/except and a log line — that's a
  swallow, not a design (PY-6).
- Queues as pressure hiders — depth alerts absent until the OOM.
- Breakers without telemetry or without half-open recovery.

## Templates
```python
class Breaker:
    def __init__(self, failures_to_open: int = 5, cooldown: float = 30.0): ...

async def call_provider(req: Request) -> Response:
    if breaker.open:
        raise ProviderUnavailable(retry_after=breaker.remaining)
    deadline = remaining_budget()                    # flows from ingress
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            async with asyncio.timeout(min(PER_TRY_TIMEOUT, deadline())):
                return await provider.send(req)      # idempotent by key
        except (TimeoutError, TransientProviderError) as exc:
            breaker.record_failure()
            if attempt == MAX_ATTEMPTS or deadline() <= 0:
                raise ProviderUnavailable() from exc
            await asyncio.sleep(full_jitter(BASE_BACKOFF * 2 ** attempt))
```
Failure-mode review table per dependency: {down, slow, malformed,
partial} × {detection, behavior, blast radius, test that proves it}.

## Checklist
- [ ] Timeout on every external wait; budgets nest ingress-down
- [ ] Retries bounded + jittered; idempotency proven or keyed
- [ ] Breakers on external dependencies; transitions evented
- [ ] Every queue bounded with chosen overflow behavior + depth telemetry
- [ ] Degraded mode written per dependency and visible when active
- [ ] Induced-failure tests for down, slow, and malformed — per dependency

## Validation
TEST_REPORT evidence: the induced-failure suite (including slow-not-down)
asserting designed behavior; COMMAND/FILE evidence of breaker events firing
in the exercised paths.

## Review
Judgment checks: walk the chain for one request — sum the worst-case
timeouts; does the edge budget hold? What duplicates if the client retries
the whole request? Which failure converts into silent data loss rather
than a visible error (find it before it finds you)?

## Failure modes
- Retry storms amplifying outages → jitter + breakers are the pair; one
  without the other under-delivers.
- Zombie work after caller timeout → cancellation propagation
  (async-task-discipline) + idempotency keys contain the damage.
- Degraded mode nobody noticed for a week → the mode's visibility
  (telemetry flag + alert) is part of the design, not optional.
- Breaker flapping → thresholds tuned against real failure bursts;
  half-open probe rate limits the oscillation.
