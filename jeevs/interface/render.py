"""Text renderers for the Prime experience.

Pure functions that turn a :class:`PrimeSession`'s state and the platform's
live data into readable panels: the conversation, an execution timeline, a
progress tree, and a Prime-focused live dashboard (current goal, phase,
specialists, failures/retries, tokens, cost). These are the terminal view; the
web and desktop clients render the same data returned by the session, over the
existing API/SSE. No new data is invented — only presented.
"""

from __future__ import annotations

from typing import Any

from jeevs.interface.personality import PRIME_NAME, narrate_phase
from jeevs.interface.session import PrimeSession


def render_conversation(session: PrimeSession, *, limit: int = 20) -> str:
    lines = ["Conversation", "=" * 40]
    for turn in session.history[-limit:]:
        who = PRIME_NAME if turn.role == "prime" else "You"
        lines.append(f"{who}: {turn.text}")
    return "\n".join(lines) + "\n"


def render_timeline(session: PrimeSession, *, limit: int = 30) -> str:
    items = session.timeline(limit=limit)
    if not items:
        return "Execution timeline\n(no activity yet)\n"
    lines = ["Execution timeline", "-" * 40]
    for item in items:
        corr = f" [{item.correlation_id[:8]}]" if item.correlation_id else ""
        lines.append(f"  #{item.sequence:<4} {item.name}{corr}")
    return "\n".join(lines) + "\n"


def render_progress_tree(session: PrimeSession) -> str:
    tree = session.progress_tree()
    if not tree:
        return "Progress\n(no directives yet)\n"
    lines = ["Progress tree", "-" * 40]
    for directive, events in tree.items():
        head = "platform" if directive == "platform" else f"directive {directive[:8]}"
        lines.append(f"▸ {head}")
        for name in events:
            lines.append(f"    • {name}")
    return "\n".join(lines) + "\n"


def render_live_dashboard(session: PrimeSession, submission_id: str = "",
                          *, telemetry: Any | None = None) -> str:
    """A Prime-focused live dashboard. If a submission id is given, its goal
    and phase head the panel; telemetry (optional) adds tokens/cost."""
    lines = [f"{PRIME_NAME} — LIVE", "=" * 48]

    if submission_id:
        try:
            status = session.status(submission_id)
        except KeyError:
            status = {}
        if status:
            lines += [
                f"  goal      {status.get('statement', '')[:60]}",
                f"  state     {status.get('state', 'unknown')}",
                f"  phase     {narrate_phase(status.get('phase'))}",
            ]
            if status.get("directive_id"):
                lines.append(f"  directive {status['directive_id'][:8]}")
            lines.append("")

    # Live specialists / activity from the progress tree.
    tree = session.progress_tree()
    directives = [k for k in tree if k != "platform"]
    lines += [
        f"  directives active/seen : {len(directives)}",
        f"  timeline events        : {sum(len(v) for v in tree.values())}",
    ]
    pending = session.pending_approvals()
    if pending:
        lines.append(f"  ⚠ approvals pending    : {len(pending)}")

    # Optional telemetry: tokens + cost (composed from Phase-5E observability).
    if telemetry is not None:
        from jeevs.observability import cost_analytics
        cost = cost_analytics(telemetry.snapshot())
        lines += ["",
                  f"  tokens                 : {int(cost['total_tokens'])}",
                  f"  cost_units             : {cost['total_cost_units']:.4f}"]

    return "\n".join(lines).rstrip() + "\n"


def render_approvals(session: PrimeSession) -> str:
    pending = session.pending_approvals()
    if not pending:
        return "No approvals pending.\n"
    lines = ["Approvals awaiting your decision", "-" * 40]
    for esc in pending:
        eid = esc.get("escalation_id", esc.get("id", "?"))
        reason = esc.get("reason", esc.get("question", ""))
        lines.append(f"  [{eid}] {reason}")
    return "\n".join(lines) + "\n"
