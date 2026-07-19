"""The ``jeevs`` command-line interface.

A local operator tool over an in-process :class:`JeevsPlatform`: it boots
the same composition the control plane serves, runs one command, and shuts
down cleanly. Commands mirror the platform's capabilities:

    jeevs init                 initialize the state directory
    jeevs create <name>        create a project
    jeevs plan <statement>     preview routing for an objective (no execution)
    jeevs execute <statement>  submit an objective and await its report
    jeevs review <id>          show a concluded directive's report
    jeevs status               platform health and active work
    jeevs dashboard            print the engineering-intelligence dashboard
    jeevs improve              surface analytics-driven improvement candidates
    jeevs plugin list          hosted capability plugins and health
    jeevs skill list           the skill library
    jeevs workflow list        active / recoverable runs
    jeevs update               improvement proposals awaiting human application

Work items for ``plan``/``execute`` are given as ``specialist:description``
pairs (``--step``), optionally with dependencies (``--step
id=implement,deps=contract,specialist=...,desc=...``). Model backing comes
from ``ANTHROPIC_API_KEY``; without it, ``execute`` fails honestly rather
than fabricating output — every other command works offline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from jeevs.organization import work_item_for
from jeevs.platform import JeevsPlatform
from jeevs.prime import Objective


def build_platform(state_dir: Path, backend: str = "sqlite") -> JeevsPlatform:
    """The composition root for the CLI (overridable in tests)."""
    return JeevsPlatform(state_dir=state_dir, backend=backend)


def _parse_step(raw: str, index: int) -> dict[str, Any]:
    """``specialist:description`` or ``key=value,key=value`` form."""
    if ":" in raw and "=" not in raw.split(":", 1)[0]:
        specialist, _, description = raw.partition(":")
        return {"specialist_id": specialist.strip(), "item_id": f"step-{index}",
                "description": description.strip(), "depends_on": ()}
    fields = dict(part.split("=", 1) for part in raw.split(",") if "=" in part)
    return {
        "specialist_id": fields["specialist"],
        "item_id": fields.get("id", f"step-{index}"),
        "description": fields.get("desc", ""),
        "depends_on": tuple(d for d in fields.get("deps", "").split(";") if d),
    }


def _objective(platform: JeevsPlatform, args: argparse.Namespace) -> Objective:
    items = []
    for i, raw in enumerate(args.step or [], start=1):
        spec = _parse_step(raw, i)
        items.append(work_item_for(
            platform.org, spec["specialist_id"], spec["item_id"],
            spec["description"], depends_on=spec["depends_on"],
        ))
    return Objective(
        statement=args.statement,
        success_criteria=tuple(args.criterion or ()),
        work_items=tuple(items),
        project=args.project or "",
    )


# -- commands -------------------------------------------------------------------

async def cmd_init(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    print(f"Initialized Jeevs state at {platform.state_dir}")
    print(f"  backend:    {platform.backend_name}")
    print(f"  workspace:  {platform.workspace}")
    print(f"  plugins:    {len(platform.runtime.plugins())} hosted")
    problems = platform.runtime.coverage_problems()
    print(f"  coverage:   {problems if problems else 'complete'}")
    model = type(platform.cognition).__name__ != "MissingCognition"
    model_note = ("configured" if model
                  else "not configured (set ANTHROPIC_API_KEY for execution)")
    print(f"  model:      {model_note}")
    return 0


async def cmd_create(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    record = await platform.projects.create(
        args.name, description=args.description or "",
        repository=args.repository or "")
    print(f"Created project {record['project_id']!r}")
    return 0


async def cmd_plan(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    """Preview routing for an objective without executing it."""
    objective = _objective(platform, args)
    print(f"Objective: {objective.statement}")
    if not objective.work_items:
        print("  (no work items; add --step specialist:description)")
        return 0
    print("Planned steps:")
    for item in objective.work_items:
        budget = item.expected_output_tokens + item.expected_context_tokens
        print(f"  - {item.item_id}: {item.description}")
        print(f"      task_class={item.task_class.value} gate={item.gate} "
              f"risk={item.risk.name.lower()} budget≈{budget}")
    return 0


async def cmd_execute(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    objective = _objective(platform, args)
    submission = platform.submit(objective)
    status = await platform.wait(submission.submission_id)
    if status["state"] == "failed":
        print(f"Directive failed: {status.get('error', 'unknown error')}",
              file=sys.stderr)
        return 1
    report = platform.submission_report(submission.submission_id)
    print(f"Outcome: {report['outcome']}")
    print(f"Summary: {report['summary']}")
    for step in report["steps"]:
        print(f"  [{step.get('status', '?')}] {step['step_id']}")
    if report.get("spend"):
        print(f"Spend: {report['spend']['actual_tokens']} tokens")
    return 0 if report["outcome"] == "completed" else 1


async def cmd_review(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    try:
        report = platform.submission_report(args.submission_id)
    except KeyError:
        print(f"No submission {args.submission_id!r}", file=sys.stderr)
        return 1
    if report is None:
        print("Directive has not concluded yet", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


async def cmd_status(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    health = platform.prime.health()
    print(f"Prime: {health.status.value} ({health.detail or 'ok'})")
    print(f"Backend: {platform.backend_name}")
    active = [platform.submission_status(s) for s in platform.submissions]
    running = [s for s in active if s["state"] == "running"]
    print(f"Submissions: {len(active)} total, {len(running)} running")
    pending = platform.prime.escalations.pending()
    if pending:
        print(f"Escalations awaiting operator: {len(pending)}")
        for esc in pending:
            print(f"  - {esc.escalation_id}: {esc.summary}")
    return 0


async def cmd_dashboard(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    print(platform.dashboard())
    return 0


async def cmd_improve(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    """Advisory only — surface candidates; nothing changes automatically."""
    analytics = platform.analytics()
    print("Improvement candidates (advisory — human review required):")
    unused = analytics.unused_skills()
    print(f"  Unused skills ({len(unused)}): {', '.join(unused) or 'none'}")
    rejections = analytics.gate_rejections()
    print(f"  Gate rejections: {rejections or 'none'}")
    violations = analytics.standards_violations()
    print(f"  Standards cited in failures: {violations or 'none'}")
    return 0


async def cmd_plugin(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    health = platform.runtime.health.snapshot()
    for reg in platform.runtime.plugins():
        h = health.get(reg.plugin_id, {})
        print(f"{reg.plugin_id:22} v{reg.version:8} "
              f"{'available' if reg.available else 'UNAVAILABLE':12} "
              f"{h.get('reliability', 'unproven')}")
    return 0


async def cmd_skill(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    for pkg in sorted(platform.library.all(), key=lambda p: p.skill_id):
        print(f"{pkg.skill_id:32} v{pkg.version:8} {pkg.meta.status.value}")
    return 0


async def cmd_workflow(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    active = await platform.recoverable_runs()
    print(f"Active / recoverable runs: {len(active)}")
    for run_id in active:
        print(f"  - {run_id}")
    return 0


async def cmd_providers(args: argparse.Namespace) -> int:
    """Provider discovery/health/benchmark — no platform boot, no keys shown."""
    from jeevs.providers import PROVIDER_CATALOG, discover

    directory = discover()
    action = args.action

    if action == "list":
        if not directory.configured:
            print("No provider configured.\n")
            print(directory.guidance())
        for row in directory.describe():
            marker = "*" if row["current"] else " "
            print(f"{marker} {row['provider']:14} {row['display_name']:22} "
                  f"model={row['model']}  {row['base_url']}")
        for provider_id, reason in directory.skipped:
            print(f"! {provider_id}: skipped — {reason}")
        unconfigured = [
            s for s in PROVIDER_CATALOG
            if all(e.spec.provider_id != s.provider_id
                   for e in directory.entries)
        ]
        if directory.configured and unconfigured:
            print("\nnot configured: " + ", ".join(
                f"{s.provider_id} ({s.env_var})" for s in unconfigured))
        return 0

    if action == "current":
        current = directory.current_id()
        if current is None:
            print("No provider configured.\n")
            print(directory.guidance())
            return 1
        entry = directory.get(current)
        print(f"{current} — {entry.spec.display_name}, model {entry.model}")
        print("failover chain: " + " -> ".join(directory.fallback_chain()))
        return 0

    if action in ("health", "benchmark"):
        if not directory.configured:
            print("No provider configured — nothing to probe.\n")
            print(directory.guidance())
            return 1
        probes = await (
            directory.benchmark(rounds=args.rounds) if action == "benchmark"
            else directory.health_check(args.provider)
        )
        for probe in probes:
            verdict = "OK  " if probe.ok else "FAIL"
            print(f"{verdict} {probe.provider_id:14} {probe.model:32} "
                  f"{probe.latency_ms:8.1f} ms  {probe.detail}")
        return 0 if all(p.ok for p in probes) else 1

    if action == "switch":
        if not args.provider:
            print("usage: jeevs providers switch <provider-id>")
            return 2
        try:
            entry = directory.switch(args.provider)
        except KeyError as exc:
            print(exc)
            return 1
        print(f"active provider for this process: {entry.spec.provider_id} "
              f"(model {entry.model})")
        print(f"to persist across sessions: export "
              f"JEEVS_PROVIDER={entry.spec.provider_id}")
        return 0

    # action == "auto"
    directory.auto()
    if args.policy:
        directory.set_policy(args.policy)
    print("automatic provider selection restored"
          + (f" (policy: {args.policy})" if args.policy else "")
          + "; unset JEEVS_PROVIDER to persist.")
    print("order: " + " -> ".join(
        e.spec.provider_id for e in directory.ordered()) or "none configured")
    return 0


async def cmd_update(platform: JeevsPlatform, args: argparse.Namespace) -> int:
    print("Jeevs never updates its knowledge or skills automatically.")
    print("Improvement proposals are produced by the intelligence pipeline")
    print("and applied by a human through normal review. Run 'jeevs improve'")
    print("to see current candidates.")
    return 0


_COMMANDS = {
    "init": cmd_init, "create": cmd_create, "plan": cmd_plan,
    "execute": cmd_execute, "review": cmd_review, "status": cmd_status,
    "dashboard": cmd_dashboard, "improve": cmd_improve, "plugin": cmd_plugin,
    "skill": cmd_skill, "workflow": cmd_workflow, "update": cmd_update,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jeevs", description="Jeevs Software — the engineering OS CLI")
    parser.add_argument("--state-dir", type=Path, default=Path(".jeevs"),
                        help="platform state directory (default: .jeevs)")
    parser.add_argument("--backend", default="sqlite",
                        help="persistence backend (memory|file|sqlite)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="initialize the state directory")

    create = sub.add_parser("create", help="create a project")
    create.add_argument("name")
    create.add_argument("--description", default="")
    create.add_argument("--repository", default="")

    for name in ("plan", "execute"):
        p = sub.add_parser(name, help=f"{name} an objective")
        p.add_argument("statement")
        p.add_argument("--step", action="append",
                       help="specialist:description (repeatable)")
        p.add_argument("--criterion", action="append", help="success criterion")
        p.add_argument("--project", default="")

    review = sub.add_parser("review", help="show a directive's report")
    review.add_argument("submission_id")

    for name in ("status", "dashboard", "improve", "update"):
        sub.add_parser(name)

    plugin = sub.add_parser("plugin", help="plugin operations")
    plugin.add_argument("action", choices=["list"], nargs="?", default="list")
    skill = sub.add_parser("skill", help="skill operations")
    skill.add_argument("action", choices=["list"], nargs="?", default="list")
    workflow = sub.add_parser("workflow", help="workflow operations")
    workflow.add_argument("action", choices=["list"], nargs="?", default="list")

    providers = sub.add_parser(
        "providers", help="AI provider discovery, health, and routing")
    providers.add_argument(
        "action", nargs="?", default="list",
        choices=["list", "current", "health", "benchmark", "switch", "auto"])
    providers.add_argument("provider", nargs="?", default="",
                           help="provider id (for switch/health)")
    providers.add_argument("--rounds", type=int, default=1,
                           help="benchmark rounds per provider")
    providers.add_argument("--policy", choices=["auto", "latency", "cost"],
                           default="", help="ordering policy for 'auto'")
    return parser


async def _run(args: argparse.Namespace) -> int:
    if args.command == "providers":
        # Provider discovery reads the environment only — no platform boot.
        return await cmd_providers(args)
    platform = build_platform(args.state_dir, args.backend)
    await platform.start()
    try:
        return await _COMMANDS[args.command](platform, args)
    finally:
        await platform.stop()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except KeyboardInterrupt:  # pragma: no cover
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
