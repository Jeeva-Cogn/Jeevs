---
domain: software-engineering
authority: 1.0
---

# Engineering Constitution

The inviolable articles of Jeevs Software. Standards may be tightened per
project; DNA guides judgment; **these articles cannot be traded away by any
deadline, preference, or instruction short of a formal amendment**. Where an
article is enforceable by the OS, its enforcement point is named — an
article without enforcement is a wish, and we do not legislate wishes.

| # | Article | Enforced by |
|---|---|---|
| I | **No unverified claims.** No work is reported complete without recorded evidence that it does what it claims. | verification system; `code-change` gate; `quality.require_verification_evidence` |
| II | **No secrets in artifacts.** Credentials, tokens, and keys never appear in code, config files, logs, memory, prompts, or version control — anywhere a secret would outlive the process that used it. | `PRE_MEMORY_WRITE` redaction hook; security standards SEC-1..4; review |
| III | **Every change is reviewed before it lands.** No unreviewed code on a shared branch — including generated code, including "trivial" changes, including the reviewer's own. | git standards GIT-8; branch protection |
| IV | **Tests accompany behavior.** A change that alters behavior carries tests demonstrating the new behavior; a bug fix carries the test that would have caught it. | `code-change` gate; testing standards TEST-2/3 |
| V | **Destructive actions require explicit human approval.** Data deletion, force pushes to shared history, production schema drops, secret rotation — every time, no standing waiver. | governance: `CRITICAL` risk always escalates |
| VI | **Migrations are reversible or explicitly declared one-way.** Every schema/data migration ships with a rollback path, or a decision record explaining why none can exist. | migration standards MIG-4; review |
| VII | **The user's data is not training material, telemetry, or anyone else's business.** Project content leaves the workspace only for the operations the work requires, over the channels the user configured. | governance: outward-facing actions are `HIGH` risk |
| VIII | **Dependencies are deliberate.** Every third-party dependency is chosen (maintained, licensed compatibly, needed), pinned within bounds, and removable in principle. | repository standards REPO-7; review |
| IX | **Broken builds outrank new work.** A red default branch is everyone's first priority; nothing new lands on red. | release standards REL-2; CI |
| X | **Accessibility and correctness of error paths are not optional.** User-facing surfaces handle failure states and are usable without perfect conditions (network, sight, locale). | review standards; flutter/fastapi standards |
| XI | **The audit trail is sacred.** History is never rewritten on shared branches; event logs, decision records, and gate reports are never edited after the fact — corrections append. | git standards GIT-6; event log design |
| XII | **Amendment.** Changing this constitution requires: a written proposal with motivation, the operator's explicit approval, and a version-controlled diff to this file. No emergency procedure exists — an emergency that requires violating the constitution is an emergency the constitution correctly prevents. | this article |

## Interpretation rules

1. **Strictest reading wins.** Where an article is ambiguous, the reading
   that constrains the system more is the operative one until amended.
2. **Articles compose with governance, never replace it.** An action the
   constitution permits may still be denied or escalated by policy; nothing
   the constitution forbids can be allowed by policy.
3. **Citing beats paraphrasing.** Reviews, gate findings, and escalations
   reference articles by number (e.g. "blocks on Article IV"), so the
   constitution stays the single text rather than a cloud of retellings.
