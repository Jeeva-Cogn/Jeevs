# Observability Wiring

## Purpose
Wire systems to explain themselves: structured logs carrying ids, canonical
metrics on every budgeted surface, correlation propagated entry-to-effect,
and alerts tied to stated budgets — with the feature, never after the
incident.

## Scope
In: structured logging, metric instrumentation, trace/correlation
propagation, dashboard and alert definitions, telemetry naming.
Out: the budgets themselves (owners state them; PERF-2), load analysis
(load-testing reads what this wires), log storage platforms
(infrastructure).

## Standards
Binding rules: PY-12 (`knowledge/standards/python-standards.md`); SEC-6 —
no secrets/PII in telemetry (`knowledge/standards/security-standards.md`);
PERF-8 (`knowledge/standards/performance-standards.md`); metric naming per
`docs/subsystems/metrics-system.md` (`subsystem.noun.unit`, low-cardinality
labels); API-11 correlation (`knowledge/standards/fastapi-standards.md`).

## Patterns
- **Logs are structured events, not prose**: one JSON-shaped record per
  event with `event` (stable snake_case name), ids (`correlation_id`,
  entity ids), and quantities — never interpolated sentences that need
  parsing back. Levels mean something: ERROR pages someone eventually,
  WARNING is actionable soon, INFO narrates state changes, DEBUG is off in
  production.
- **Correlation as a context variable**: accept/generate the request id at
  ingress, store in a `contextvars.ContextVar`, inject into every log
  record via a filter and into outbound calls via headers — propagation is
  plumbing, not per-call-site discipline (API-11).
- **Metrics from the canonical scheme**: counters for totals, gauges for
  levels, histograms for durations/sizes; names `noun.unit` under the
  owning surface; labels from closed sets only (route template, not URL;
  status class, not full status text) — cardinality is a cost you pay
  forever.
- **Instrument the budgeted surface, exactly** (PERF-8): every surface
  with a stated budget gets its duration histogram and error counter; the
  alert encodes the budget ("p95 > 300ms for 10m") — a threshold without
  an alert is decoration (PERF-2).
- **OpenTelemetry at the seams** where tracing is in play: instrument the
  HTTP server, HTTP client, and DB driver via the standard instrumentations
  first; hand spans only around genuinely opaque hot sections.
- **Redaction at the emitter**: a logging filter strips known-sensitive
  keys (authorization, password, token, cookie) as the backstop; the
  primary rule remains "log ids, not payloads" (SEC-6).

## Anti-patterns
- `print()` and f-string prose logs (PY-12) — unqueryable narrative.
- Logging request/response bodies "for debugging" — PII/secrets time bomb.
- Per-user/per-id metric labels — the cardinality explosion.
- ERROR-level noise for expected conditions (validation failures are INFO
  with counters) — alarm fatigue is an outage multiplier.
- Dashboards nobody named an owner or a question for — decoration.
- Telemetry added during the incident, removed after — it was the missing
  half of the fix; keep it.

## Templates
```python
request_id: ContextVar[str] = ContextVar("request_id", default="-")

class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = request_id.get()
        return True

logger.info("invoice.voided", extra={
    "invoice_id": invoice.id, "tenant_id": ctx.tenant_id,
    "duration_ms": elapsed_ms,
})
```
Alert definition rides the budget: `invoice_api.request_duration.seconds
{route="/api/v1/invoices"} p95 > 0.3 for 10m -> page; runbook: [link]`.

## Checklist
- [ ] Structured records with stable event names; ids and quantities, no prose payloads
- [ ] Correlation propagated: ingress → logs → outbound headers
- [ ] Every budgeted surface: histogram + error counter + budget-encoded alert
- [ ] Labels from closed sets; cardinality reviewed
- [ ] Redaction filter installed; no secret/PII keys emitted
- [ ] Each dashboard states its question and its owner

## Validation
COMMAND/FILE evidence: captured emissions from an exercised path showing
names, correlation id, and redaction behavior; the alert definitions with
their budgets; for tracing, one end-to-end trace across a service boundary.

## Review
Judgment checks: take one user-visible outcome and reconstruct its path
from telemetry alone — where does the trail break? Would each alert's page
be actionable at 3 a.m. (runbook linked)? What is the most expensive label
and is it worth its cardinality?

## Failure modes
- Incident with no trail → the wiring-with-the-feature rule failed in
  review; REV checklist item, not heroics later.
- Alert fatigue → every page traces to a budget and a runbook; alerts
  failing that audit are deleted, not muted.
- Telemetry cost explosion → cardinality audit (labels) and sampling
  decisions recorded; cost is a PERF-9-style ceiling with an owner.
- Correlation lost at the queue/job boundary → the id travels in the
  message envelope; consumers restore the ContextVar first thing.
