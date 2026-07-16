# Threat Modeling

## Purpose
Find the attack before the attacker does: map trust boundaries, enumerate
abuse cases per boundary, and rank mitigations by exploitability × impact —
at design time, when fixes are cheap.

## Scope
In: trust-boundary mapping, threat enumeration, abuse cases, mitigation
ranking, acceptance records, AI-surface injection review.
Out: implementing the mitigations (the owning specialists), dependency
advisories (dependency-audit), incident response (SEC-13 process).

## Standards
Binding rules: SEC-5..10, SEC-12/13
(`knowledge/standards/security-standards.md`); PRM-7/8
(`knowledge/standards/prompt-standards.md`); CRITICAL findings escalate
immediately, no batching (SEC-13); Article II.

## Patterns
- **Model the data flows, not the org chart**: a diagram of components,
  stores, and every arrow that crosses a trust boundary (internet→service,
  service→DB, service→third-party, user-content→model). The boundaries are
  where threats live; unlisted arrows are the first finding.
- **STRIDE per boundary as the checklist**: Spoofing (who can fake this
  caller?), Tampering (what mutates in transit/storage?), Repudiation
  (would we know who did it? — the audit trail question), Information
  disclosure (what leaks through errors/logs/timing?), Denial of service
  (what's unbounded? — PERF-5's security twin), Elevation (how does data
  become instructions? — includes SQL, shell, *and prompts*).
- **Abuse cases in attacker voice**: "As a tenant admin, I enumerate other
  tenants' invoice ids" — concrete, testable, and each either has a
  mitigation or an explicit, signed acceptance.
- **Rank by exploitability × impact**: remote-unauthenticated-easy beats
  local-authenticated-hard regardless of impact parity; the ranked list is
  the deliverable — unranked lists cause panic or neglect, nothing
  between.
- **AI surfaces get the elevation treatment** (SEC-12): every path where
  external content reaches a model, and every path where model output
  reaches a side effect, is a boundary on the diagram with its layered
  mitigations (framing, least-privilege tools, governed execution) named.
- **Re-model on boundary movement**: a new integration, a new inbound
  webhook, a new tool given to a model — each moves the surface; the model
  document updates with the change that moves it (DOC-5 discipline).

## Anti-patterns
- Threat modeling as a compliance document nobody implements — every HIGH+
  threat gets an owner and lands in the plan.
- Modeling the happy architecture while the debug endpoint, admin script,
  and cron job go unexamined — secondary paths are primary targets.
- "We use TLS" as the answer to tampering — transport is one boundary of
  many.
- Accepting risks silently by not writing them down — acceptance is a
  recorded decision with a name on it.
- Copy-pasted generic threat lists — threats bind to *this* system's
  arrows or they're noise.

## Templates
Threat register entry:
```
id: TM-2026-014
boundary: public API -> invoice service (unauthenticated internet)
threat (S): credential stuffing against /auth/token
abuse case: attacker replays breached credential lists at the token endpoint
exploitability: high (public, scriptable)   impact: account takeover -> high
mitigation: rate limit per IP+account, uniform 401s (auth skill), lockout
            telemetry alert (observability)          owner: auth-systems
status: mitigation planned in directive D-... | accepted-by: — 
```

## Checklist
- [ ] Data-flow diagram current; every boundary arrow enumerated
- [ ] STRIDE walked per boundary, including AI ingress/egress paths
- [ ] Abuse cases concrete and testable
- [ ] Every threat: mitigation-with-owner or recorded acceptance
- [ ] Ranked list; CRITICAL items escalated immediately (SEC-13)
- [ ] Model document updated by the change that moved the boundary

## Validation
FILE evidence (document gate): the model with diagram, register, and
rankings; cross-check — every mitigation names its owner and its landing
place (directive/issue); spot-verify one mitigation's test exists where
claimed.

## Review
Judgment checks: attack your own model — which arrow would *you* pick, and
is it on the diagram? Do the acceptances actually belong to someone with
the authority to accept them (governance question)? Does any mitigation
assume a control this repo doesn't have yet?

## Failure modes
- The model ages while the system moves → binding updates to
  boundary-moving changes is the fix; a stale model is DOC-10 material.
- Findings ranked by fear, not exploitability → the two-axis rule keeps
  drama out of the queue.
- Modeled-but-unmitigated HIGHs accumulating → they're plan items with
  owners, so they age like any overdue work — visibly.
- The AI elevation path modeled once, then tools were added → every new
  tool re-opens the egress boundary; make it a review trigger.
