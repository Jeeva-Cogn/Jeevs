# Validation Run — Operator Priority Projects

Prime running the **operator's real priority projects** through the complete
delivery pipeline, and recording the honest result. Reproduce:
`python -m jeevs.validation --spec expense-tracker` (or `--level N`).

## Honest scope

This environment has **no model API key**. Prime therefore runs the full
directive pipeline (assess → plan → delegate → verify → report) and each
directive **concludes**, but **generation is unavailable, so no application
code is produced** — every record shows `tokens=0` and leaves all qualitative
quality metrics **unscored (never fabricated)**. These are *pipeline-execution
records*, not completed builds. With `ANTHROPIC_API_KEY` set, the same harness
records real tokens/cost/confidence/coverage and populates the benchmark trends.

## Deliveries (measured, this run)

| # | Project | State | Pipeline time | Tokens | Coverage |
|---|---|---|---|---|---|
| 1 | expense-tracker | concluded | ~3.4 ms | 0 | not scored (no build) |
| 2 | careeros | concluded | ~2.7 ms | 0 | not scored |
| 3 | credit-society | concluded | ~1.5 ms | 0 | not scored |
| 4 | job-portal | concluded | ~3.0 ms | 0 | not scored |
| 5 | personal-portfolio | concluded | ~2.6 ms | 0 | not scored |
| 6 | operator-crm | concluded | ~2.5 ms | 0 | not scored |
| 7 | inventory-system | concluded | ~2.8 ms | 0 | not scored |
| 8 | ai-research-assistant | concluded | ~2.6 ms | 0 | not scored |
| 9 | developer-dashboard | concluded | ~2.7 ms | 0 | not scored |
| 10 | internal-jeevs-tools | concluded | ~2.1 ms | 0 | not scored |

**Summary:** 10 deliveries, all `concluded`; average pipeline time ≈ 2.6 ms;
0 tokens / 0 cost (no model backend). Absolute times are machine-dependent.

## Continuous benchmarking

`BenchmarkHistory` recorded all ten deliveries and computes trends, deltas, and
averages across them. With no model backend the numeric quality/cost/coverage
series are 0/None by honest necessity; the trend machinery is in place and will
populate once a key is configured.

## Self-validation reports (advisory — operator approval mandatory)

`generate_reports` produced the ten advisory report kinds; **every one is
`auto_apply=False` / `requires_operator_approval=True`** — Jeevs is never
auto-modified. Grounded in this run:

- **engineering:** "Configure a model backend (`ANTHROPIC_API_KEY`) — Prime
  could plan but not generate, so no code was produced to review."
- **failure_analysis:** "No delivery failures observed." (10/10 concluded)
- **time_analysis:** "Average execution ≈ 0.003 s across 10 deliveries."
- **cost_analysis:** "Total recorded cost 0.0000 units (0 without a model backend)."
- **architecture / prompt / knowledge / tool / specialist / risk:** "No findings
  without completed, scored deliveries — re-run with a model backend to gather
  evidence."

## Lessons learned & recommendations

1. **The pipeline runs cleanly for all ten projects** — planning, delegation,
   and conclusion work with zero failures. The single blocker to real delivery
   is a model backend.
2. **Set `ANTHROPIC_API_KEY`** and re-run to produce real builds, quality
   scores, and populated benchmark trends. No code change is required — the
   harness is ready.
3. All recommendations remain advisory; no change is applied without operator
   approval.
