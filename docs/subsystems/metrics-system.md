# Metrics System

**Package:** `jeevs/metrics/` · **Boot position:** 4th — early, so every
later subsystem's behavior is measurable from its first action.

## Purpose

The metrics system answers "is the OS getting better or worse?" with numbers
instead of impressions. A permanent platform must notice its own
degradations — a skill whose success rate is slipping, a model whose
fallbacks are spiking, a gate that suddenly fails constantly — and every one
of those is a time series, not an anecdote.

## Instruments

Three instrument types cover every need; more would invite misuse:

| Instrument | Semantics | Example |
|---|---|---|
| **Counter** | monotonic total | `workflow.failures.total` |
| **Gauge** | point-in-time value | `tokens.budget_utilization.ratio` |
| **Histogram** | distribution (count/mean/min/max in Phase 1) | `workflow.step_duration.seconds` |

Instruments accept **labels** (sorted key-value pairs) for dimensional
breakdown: `tokens.spent.total{model=claude-sonnet-5}`. Label values must be
low-cardinality (model ids, gate names, skill ids — never run ids or free
text), because every distinct label set is a stored series.

## Canonical names

All core metric names live in `CoreMetrics` — dashboards and alerts must
never chase renamed strings. Convention: `<subsystem>.<noun>.<unit>`.
The core set, by what it watches:

- **Throughput/reliability:** `workflow.runs.total`,
  `workflow.failures.total`, `workflow.step_duration.seconds`,
  `workflow.step_retries.total`
- **Token economics:** `tokens.spent.total` (by model),
  `tokens.budget_utilization.ratio`, `tokens.compactions.total`
- **Quality:** `quality.gate_failures.total` (by gate),
  `verification.failures.total`
- **Governance posture:** `governance.escalations.total`,
  `governance.denials.total`
- **Extensions:** `extension.plugin_failures.total`,
  `extension.skill_success.ratio` (by skill)
- **Routing:** `routing.fallbacks.total`

Plugin metrics (via the `metrics` capability) are namespaced under the
plugin id.

## Emission model: events first

Most core metrics are **derived, not emitted**: a bus subscriber maps events
to instruments (`workflow.step.failed` → increment failures; the step
duration in the payload → observe the histogram). Consequences:

- Instrumenting a subsystem usually means *emitting the right events*, which
  it must do anyway for audit — one discipline, two payoffs.
- Metrics can be recomputed from the persisted event log, so a registry bug
  loses a dashboard, not the data.

Direct `count`/`gauge`/`observe` calls are for genuinely non-event values
(utilization gauges, snapshot stats from `KnowledgeIndex.stats()`).

## Storage and export

The registry is in-memory; a flush loop serializes `snapshot()` (a
JSON-safe rendering, labels formatted `name{k=v}`) to `.jeevs/metrics/`
every `metrics.flush_interval_seconds`. Exporters are deliberately **not**
core: Prometheus/OTLP exporters attach as plugins reading the same
snapshot, so the OS carries no exporter dependencies.

Disabling metrics (`metrics.enabled: false`) turns every instrument call
into a no-op — the emission sites stay in place, unconditionally cheap.

## What the numbers are for

The review loop, not vanity dashboards. Standing questions each metric
answers:

| Question | Signals |
|---|---|
| Is quality drifting? | gate failures by gate, verification failures, skill success rates |
| Is money going to the right models? | spend by model × the class routing sent it for |
| Is autonomy calibrated? | escalations (too many → thresholds too tight; approved-always → codify a policy), denials |
| Is the platform healthy? | plugin failures, routing fallbacks, step retries |

## Design rules

1. Canonical names only; a renamed metric is a breaking change.
2. Labels are dimensions, not payloads — low cardinality, closed sets.
3. Metrics never block: registry calls are non-throwing and O(1); a metrics
   failure must be invisible to the work being measured.

## Phase roadmap

Phase 1: instruments, registry, canonical names, snapshot shape. Phase 3:
the event→metric deriver, the flush loop, exporter plugins, and the
review-loop report (a periodic digest workflow summarizing the standing
questions above).
