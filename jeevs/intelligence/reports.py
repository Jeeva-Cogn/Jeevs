"""Dashboard rendering — the analytics, readable.

One markdown dashboard covering the nine analytics areas. Sections render
only when they have data ("no data yet" is stated, never faked), and every
number traces to an analytics method a test can call.
"""

from __future__ import annotations

from jeevs.intelligence.analytics import AnalyticsEngine
from jeevs.intelligence.records import ObservationStore


def _table(headers: tuple[str, ...], rows: list[tuple]) -> list[str]:
    if not rows:
        return ["_no data yet_"]
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def render_dashboard(store: ObservationStore, analytics: AnalyticsEngine,
                     *, limit: int = 10) -> str:
    snapshot = store.snapshot()
    lines: list[str] = [
        "# Engineering Intelligence Dashboard",
        "",
        f"Observations: {snapshot['directives']} directive(s), "
        f"{snapshot['steps']} step(s) · record schema v{snapshot['record_version']} "
        f"· generated {snapshot['generated_at']}",
        "",
        "## Workflow analytics",
        "",
        "**Slowest workflows (total step duration, ms):**",
        *_table(("directive", "duration_ms"), analytics.slowest_directives()[:limit]),
        "",
        "**Highest-cost workflows (tokens × model tier):**",
        *_table(("directive", "cost_units"),
                [(d, round(c, 1)) for d, c in analytics.cost_by_directive()[:limit]]),
        "",
        "## Specialist analytics",
        "",
        "**Top token consumers:**",
        *_table(("specialist", "tokens"), analytics.token_consumers()[:limit]),
        "",
        "**Budget exceedances (worst first):**",
        *_table(("specialist", "budget", "utilization"),
                analytics.budget_exceedances()[:limit]),
        "",
        "**Collaboration (co-occurrence per directive):**",
        *_table(("pair", "directives"),
                [(f"{a} + {b}", n) for (a, b), n in analytics.collaboration_pairs()[:limit]]),
        "",
        "## Skill analytics",
        "",
        "**Most-consumed skills:**",
        *_table(("skill", "consumptions"), analytics.skill_usage()[:limit]),
        "",
        f"**Unused skills:** {', '.join(analytics.unused_skills()) or '_none_'}",
        f"**Outdated (deprecated-but-used):** "
        f"{', '.join(analytics.outdated_skills()) or '_none_'}",
        "",
        "## Plugin analytics",
        "",
        "**Failures by plugin:**",
        *_table(("plugin", "failures"), analytics.plugin_failures()[:limit]),
        "",
        "## Token & context analytics",
        "",
        "**Spend by model:**",
        *_table(("model", "tokens"), analytics.model_usage()[:limit]),
        "",
        f"**Context reuse:** skill-backed steps "
        f"{analytics.context_reuse().get('skill_backed_steps', 0):.0%}",
        "",
        "## Verification & quality analytics",
        "",
        "**Gate rejections:**",
        *_table(("gate", "rejections"), analytics.gate_rejections()[:limit]),
        "",
        "**Standards cited in failures:**",
        *_table(("rule", "citations"), analytics.standards_violations()[:limit]),
        "",
        "**Verification failures by workflow:**",
        *_table(("directive", "failures"),
                analytics.verification_failures_by_directive()[:limit]),
        "",
        "## Project analytics",
        "",
        f"**Clarification rate:** {analytics.clarification_rate():.0%} of directives",
    ]
    return "\n".join(lines) + "\n"
