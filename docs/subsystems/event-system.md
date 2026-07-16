# Event System

**Package:** `jeevs/events/` · **Boot position:** 2nd (the bus itself is
kernel-owned and exists pre-boot; the subsystem attaches persistence).

## Purpose

The event system is the OS's nervous system: every observable state change —
a step finishing, a budget threshold crossing, a policy denying, a plugin
failing — is announced as an immutable `Event` on one shared bus. Metrics,
audit, memory consolidation, and (in later phases) user-facing progress
reporting are all *subscribers*; none of them requires the emitting subsystem
to know they exist.

## Events versus hooks — the load-bearing distinction

| | Event | Hook |
|---|---|---|
| Tense | past — "this happened" | future — "this is about to happen" |
| Can veto? | never | yes (pre-action points) |
| Coupling | emitter unaware of subscribers | caller waits for the chain |
| Failure | subscriber errors isolated, logged | pre-action errors fail closed |

Anything that must be able to *stop* an action is a hook. Anything that
*reacts to* an action is a subscriber. Conflating the two — e.g. a subscriber
that tries to enforce policy — is an architecture violation.

## The contract

- **`Event`** (frozen dataclass): dot-delimited `name`, an `EventCategory`
  for coarse filtering and retention, a JSON-serializable `payload` (events
  are persisted and replayed; they cannot carry live object references), the
  emitting `source`, a `correlation_id`, a unique `event_id`, and a UTC
  timestamp.
- **`CoreEvents`**: the canonical name catalog. Core code, plugins, and
  future agents reuse these constants — re-declared strings drift and break
  greps. Naming convention: `<subsystem>.<noun>.<verb-past-tense>`, e.g.
  `workflow.step.completed`, `tokens.budget.exhausted`.
- **`EventBus`**: `subscribe(pattern, fn) -> unsubscribe`, `await
  publish(event) -> delivered_count`, and `publish_soon(event)` for
  synchronous code paths. Patterns are exact names, a namespace wildcard
  (`workflow.*`), or `*`.

## Correlation

The kernel assigns a `correlation_id` at request ingress; every subsystem
propagates it into the events it emits. One user request is therefore one
filterable thread through the entire event log — the primitive that makes
"show me everything that happened for this task" a query instead of an
investigation.

## Delivery semantics (Phase 1 reference bus)

- **At-most-once, in-process.** Durability is the event *log's* job — an
  audit subscriber on `*` appends every event to `.jeevs/events/` — not the
  transport's.
- **Isolation.** A raising subscriber is logged with the event id and
  skipped. An event consumer must never be able to fail the producer's
  action.
- **Ordering.** One event's subscribers run sequentially in registration
  order (deterministic per event); distinct events may interleave.
- **Unsubscription is first-class.** `subscribe` returns a detach callable;
  the plugin system requires it for clean unload.

The `EventBus` API is the contract; a distributed transport (e.g. Redis
streams) can replace the implementation in a multi-process phase without
touching any subscriber.

## Who subscribes to what (core wiring)

| Subscriber | Pattern | Why |
|---|---|---|
| audit log | `*` | complete persisted record under `.jeevs/events/` |
| metrics deriver | `*` | maps events to instruments (see metrics doc) |
| memory (episodic) | `workflow.*`, `governance.*`, `quality.*` | raw material for consolidation |
| token engine | `workflow.run.*` | opens/closes budgets with run lifecycle |
| (Phase 2) Prime | `workflow.*`, `governance.policy.escalated` | progress reporting and escalation surfacing |

## Design rules

1. **Emit at every state transition**, not just failures — absence of events
   is indistinguishable from a hang.
2. **Payloads carry identifiers, not blobs.** A step-completed event carries
   the run and step ids; consumers needing the full output fetch it from the
   run store.
3. **New names join the catalog.** A plugin emitting custom events namespaces
   them under its plugin id (`plugin.<id>.<noun>.<verb>`).

## Phase roadmap

Phase 1: bus, catalog, semantics. Phase 3: the persistent audit subscriber
(with retention by `EventCategory`) and replay tooling; a distributed
transport only if/when the OS goes multi-process.
