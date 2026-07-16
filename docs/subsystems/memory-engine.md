# Memory Engine

**Package:** `jeevs/memory/` · **Boot position:** 7th — after tokens, before
context (memory registers as a context source).

## Purpose

Memory is what makes Jeevs a *permanent* platform instead of a stateless
tool: the OS remembers what happened, distills what is true, and accumulates
what works — across sessions, across projects, indefinitely. The design
mirrors how engineering organizations actually retain knowledge, splitting
memory into three kinds with different write paths, lifetimes, and trust
levels.

## The three kinds

| Kind | Contains | Written by | Lifetime |
|---|---|---|---|
| **Episodic** | what happened: completed tasks, decisions, failures and their causes | workflow engine, automatically, from the event stream | `episodic_retention_days` (default 90) |
| **Semantic** | what is true: project facts, user preferences, conventions, environments | consolidation only — never directly during work | indefinite; superseded, not expired |
| **Procedural** | how to do things: procedures with success/failure statistics | consolidation, from repeated episodic successes | indefinite; promotes into skills |

The write-path asymmetry is deliberate: work in progress records *events*
(cheap, factual, unfiltered); durable *beliefs* are only formed by
consolidation, a reflective pass with the time to check for contradictions.
An OS that wrote "facts" mid-task would remember its own confusions.

## The record model

`MemoryRecord` is immutable: kind, `subject` (stable topic key — project
name, technology, workflow id — enabling scoped recall), content, `source`,
`confidence` (0–1), tags, and `supersedes`. Corrections never edit in place —
a new record supersedes the old one, and recall excludes superseded records
while the audit trail keeps them. Confidence rises with confirmations and
falls with contradictions during consolidation; recall can set a
`min_confidence` floor.

## Reading: memory is a context source

Callers never query memory ad hoc. The memory engine implements
`ContextSource`; recall happens inside context assembly, which means it is
always relevance-ranked, token-budgeted, and hook-governed. A step about the
user's FastAPI project gets semantic records with `subject` scoped to that
project ranked above everything else. (`MemoryQuery` is the internal contract
between the context source and the store.)

## Writing: the redaction gate

Every write passes the `PRE_MEMORY_WRITE` hook point, where the **mandatory**
secret-redaction hook and retention policies attach. Secrets in memory is the
classic failure of long-lived AI systems; here the gate is structural — the
store is only reachable through the hooked write path. Every write emits
`memory.record.written`.

## Consolidation

Runs after every `semantic_review_after_writes` episodic writes (default 50).
One pass:

1. Reviews recent episodic records for patterns and contradictions.
2. Promotes recurring facts to semantic records; repeated successful
   procedures to procedural records.
3. Resolves contradictions by superseding, adjusting confidence on both
   sides.
4. Expires episodic records past retention.
5. Emits a `ConsolidationReport` (reviewed / promoted / resolved / expired
   counts) to metrics.

Procedural records that keep succeeding become *skill drafts* for human
review — the memory → skill promotion pipeline described in
[`skill-system.md`](skill-system.md).

## The store contract

`MemoryStore` (protocol): `write`, `recall` (best-first, superseded records
excluded), `forget` (hard delete — user-requested removal and retention
expiry). Phase 3's reference backend is SQLite under `.jeevs/memory/`; a
vector-search backend is a drop-in replacement because *ranking quality is
the store's concern* — the contract only promises "best first."

## Design rules

1. **Memory is not knowledge.** Learned-by-working vs. given-to-study;
   different provenance, different trust, different subsystems. See
   [`knowledge-system.md`](knowledge-system.md).
2. **Forgetting is a feature.** Unbounded episodic memory degrades recall
   precision; retention and supersession are quality mechanisms, not
   housekeeping.
3. **The user owns memory.** `forget` honors deletion requests completely —
   hard delete, not tombstoning.

## Phase roadmap

Phase 1: kinds, record/query contracts, store protocol, consolidation
report shape. Phase 3: SQLite store, the consolidation implementation
(itself a routed, budgeted workflow), FTS/embedding recall.
