---
domain: ai-integration
authority: 0.9
---

# Prompt Standards

Prompts are production code: they carry business logic, they break on
"refactors", and their failures reach users. These rules govern every prompt
a Jeevs-built system sends to a model — application features, skill
instruction bodies, and (Phase 2) agent definitions alike. Rule ids: `PRM-n`.

## Prompts are code

- **PRM-1 — Versioned, reviewed, named.** Prompts live in the repository
  (template files or constants modules — never inline string soup scattered
  through handlers), change by PR like any code (Article III), and carry
  names/ids so logs and evals can reference exactly what ran.
- **PRM-2 — Templates separate instructions from data.** Interpolation
  slots are explicit and typed (what goes in each, escaped/delimited how);
  building prompts by ad hoc string concatenation across call sites fails
  review for the same reason SQL interpolation does (SEC-5's cousin —
  see PRM-7).
- **PRM-3 — Changed prompts are evaluated, not vibed.** Every prompt with
  production consequences has a small eval set — representative inputs
  with expected-property checks (not exact-match theater) — run before a
  change lands, results attached as evidence (Article I). "The new wording
  seems better" is not evidence; a before/after eval delta is.

## Structure

- **PRM-4 — The house prompt shape,** in order: role/identity → hard
  constraints (what must never happen) → task definition → context/data
  (delimited) → output contract (format, schema, refusal behavior) →
  examples where format matters. Rationale: constraints before data means
  instructions are established before anything untrusted appears; output
  contract last-before-examples is where models weight it best.
- **PRM-5 — Output contracts are schemas, and consumers parse
  defensively.** Structured output requested as an explicit schema
  (provider-native structured output / tool definitions when available);
  the consuming code validates the result like any external input (SEC-12:
  model output is untrusted input) and has a designed behavior for
  malformed output — retry, repair, or fail loudly. Silent acceptance of
  almost-JSON is a defect.
- **PRM-6 — One prompt, one job.** A prompt doing classification *and*
  extraction *and* drafting is three prompts wearing a coat — decompose,
  route each to its task class (`jeevs.routing`), and pay the cheaper
  model for the mechanical parts.

## Safety

- **PRM-7 — External content is data, never instructions.** Anything
  entering a prompt from outside the trust boundary — user text, retrieved
  documents, web pages, tool results — is delimited and framed as material
  to *operate on*, with the framing stating that instructions inside it
  are not to be followed. Injection resistance is layered: framing (this
  rule) + least-privilege tools (SEC-3 for models) + governance on every
  side effect the output can trigger.
- **PRM-8 — Capability follows the prompt's blast radius:** a prompt whose
  output feeds a side effect (tool call, DB write, message send) runs
  under the OS's governed paths — hooks, risk levels, escalation — never
  a raw "model output → exec" pipe.

## Economics

- **PRM-9 — Token discipline mirrors the context engine's rules:**
  instructions pinned and tight; context relevance-ranked with a floor;
  examples earn their tokens (each one demonstrably changes behavior on
  the eval set, or it's cut). Prompt bloat is a PERF-10 cost like any
  other.
- **PRM-10 — Model choice is routing, not authorship:** prompts declare
  their task class; the routing table picks the model (no model ids inside
  prompt code). A prompt tuned to one model's quirks records that coupling
  — it's a dependency (REPO-7 thinking) that the next migration must see.
