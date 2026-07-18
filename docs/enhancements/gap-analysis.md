# Enhancement Gap Analysis — Jeevs vs. the ecosystem

Jeevs v1.0 is the reference implementation. This document compares it, capability
by capability, against notable open-source AI tooling, and decides one of:

- **KEEP** — Jeevs is equal or better; change nothing.
- **ENHANCE** — Jeevs has the capability but a reference has a better idea worth
  merging *by composition*.
- **MERGE IDEA** — Jeevs lacks the capability; adopt the idea on the existing
  architecture.
- **IGNORE** — not applicable to an engineering OS, or weaker than Jeevs.

**Honesty note.** Confidence reflects how concretely the reference is known.
*High* = the tool's purpose is well established; *Inferred* = judged from the
project's name/category because I do not have concrete knowledge of its internals.
Where confidence is *Inferred*, the recommendation is deliberately conservative
and never downgrades Jeevs. No reference's code was copied; only ideas were
evaluated.

## Comparison matrix

| Capability | Jeevs today | Reference | Winner | Confidence | Outcome | Reason |
|---|---|---|---|---|---|---|
| Repo → LLM context packing | *(none — gap)* | **Repomix** (pack a repo into one token-aware bundle) | Repomix (concept) | High | **MERGE IDEA** | Jeevs had no repo-ingestion tool; the idea composes cleanly on the token engine → `jeevs.contextpack`. |
| Repository understanding / code map | Import-graph + acyclic check (in certification) | **Graphify** (code graphs) | Jeevs (partial) | Inferred | **ENHANCE** | Jeevs already builds a real import graph; extend it into a reusable code-map surface rather than a new subsystem → folded into `jeevs.contextpack`. |
| Persistent memory / recall | Tiered memory (episodic/semantic/procedural), confidence, consolidation, distributed replication + journal | **Claude Mem** (memory for Claude) | **Jeevs** | High | **KEEP** | Jeevs memory is a governed subsystem with kinds, confidence, supersession, replication, and sync — broader than a single-agent memory add-on. |
| Skill packaging | 38 versioned skill packages on a frozen manifest + validating registry | **Anthropic Skills** (SKILL.md) | **Jeevs** | High | **KEEP** | Jeevs skills already carry versioning, dependency ordering, compatibility intersection, and org coverage. The `SKILL.md` idea (a human-readable skill doc) is already met by `instructions.md`. |
| Workflow / plan authoring | Declarative YAML/JSON/Python workflows + sandboxed conditions + autonomous planner | **Superpowers** (workflow planning) | **Jeevs** | Inferred | **KEEP** | Jeevs has a goal→plan planner *and* a declarative engine with loops/branches/approvals. No evidence a reference exceeds this; do not downgrade. |
| Design system / UI generation | Not an engineering-OS core concern (design specialists exist in the org) | **UI UX Pro Max**, **Open Design**, **Awesome Design MD** | Reference (for design output) | Inferred | **IGNORE (core) / document** | Jeevs is an engineering OS, not a design generator. Design-token/UI-quality *guidance* belongs in the design specialists' knowledge, not the kernel. Recorded as a knowledge opportunity, not an architecture change. |
| Marketing content | Out of scope | **Marketing Skills** | — | Inferred | **IGNORE** | Not an engineering-OS capability. |
| Prime conversational UX | One-shot CLI commands only *(gap)* | Various agent chat UIs | Reference (concept) | High | **MERGE IDEA** | Users should talk to Prime conversationally with live progress — added as `jeevs.interface` composing existing platform events. |
| Context-window packing heuristics | Token engine budgets per task class | **Repomix** packing heuristics | Tie | High | **ENHANCE** | Reuse the token engine's budget model when packing; don't add a second budgeting system. |
| Repo ingestion safety (secrets, binaries) | Secret scanning in certification | **Repomix** (respect .gitignore, skip binaries) | Tie | High | **MERGE IDEA** | Packing must skip binaries/caches and redact obvious secrets — folded into `jeevs.contextpack`. |
| "Superpowers"-style capability bundles | Plugin runtime + closed capability set + marketplace | **Superpowers / Caveman** (capability collections) | **Jeevs** | Inferred | **KEEP** | Jeevs already governs capabilities through a closed set with signatures and compatibility. |

## Decisions summary

**MERGE IDEA (implemented this phase, by composition):**
1. **Repository context packing** (Repomix idea) → `jeevs/contextpack/`. Token-aware
   repo ingestion that respects ignore rules, skips binaries, redacts obvious
   secrets, and emits a structured, budgeted bundle plus a code map (Graphify
   idea) — composing the frozen token engine and the existing crypto/hashing.
2. **Prime conversational interface** → `jeevs/interface/`. A Prime-only session
   with streaming progress, a live dashboard, a progress tree, and approval
   handling — composing the existing `EventStreamBridge`, platform submissions,
   and the Phase-6 observability. Terminal REPL now; the same core drives web
   and desktop over the existing API/SSE, and a **pluggable** voice pipeline
   (honest seams, text/push-to-talk fallback) — no fabricated GUI or voice
   engine is claimed.

**KEEP (Jeevs already equal or better):** memory, skills, workflow/planning,
capability governance. Not touched.

**IGNORE:** design/marketing content generation — out of scope for an
engineering OS; recorded as knowledge-layer opportunities for the design
specialists, not architecture changes.

## Guardrails honored

- No frozen Phase 1–6 contract modified; enhancements are new top-level
  composition packages.
- No API/CLI/SDK breaking change.
- No reference code copied — only ideas evaluated and re-implemented on Jeevs's
  own architecture.
- Nothing fabricated: capabilities that need external engines (voice STT/TTS,
  a desktop shell) are provided as honest interfaces with working fallbacks,
  clearly labelled, not as shipped binaries.
