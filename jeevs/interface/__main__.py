"""Terminal chat with Prime.

    python -m jeevs.interface

Talk to Prime in plain language. Commands: /timeline, /progress, /dashboard,
/approvals, /approve <id>, /reject <id>, /interrupt <submission>, /new <goal>,
/clear, /resume [id], /summary, /specialists, /repo <path>, /quit.
Model-backed execution needs ANTHROPIC_API_KEY; without it you can still drive
the interface and watch the structure (planning, delegation, timeline).
"""

from __future__ import annotations

import asyncio
import sys

from jeevs.interface.personality import GREETING, PRIME_NAME
from jeevs.interface.render import (
    render_approvals,
    render_live_dashboard,
    render_progress_tree,
    render_timeline,
)
from jeevs.interface.session import PrimeSession


async def _repl() -> int:
    from jeevs.platform import JeevsPlatform

    platform = JeevsPlatform()
    await platform.start()
    session = PrimeSession(platform)
    last_submission = ""
    print(f"{PRIME_NAME}: {GREETING}\n(type /quit to exit)")
    try:
        while True:
            try:
                line = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                continue
            if line in ("/quit", "/exit"):
                break
            if line == "/timeline":
                print(render_timeline(session))
                continue
            if line == "/progress":
                print(render_progress_tree(session))
                continue
            if line == "/dashboard":
                print(render_live_dashboard(session, last_submission))
                continue
            if line == "/approvals":
                print(render_approvals(session))
                continue
            if line.startswith("/approve "):
                print(session.approve(line.split(" ", 1)[1]))
                continue
            if line.startswith("/reject "):
                print(session.reject(line.split(" ", 1)[1]))
                continue
            if line.startswith("/interrupt "):
                ok = await session.interrupt(line.split(" ", 1)[1])
                print(f"{PRIME_NAME}: "
                      f"{'interrupted.' if ok else 'nothing to interrupt.'}")
                continue
            if line == "/clear":
                session.clear_goal()
                print(f"{PRIME_NAME}: cleared the current goal.")
                continue
            if line == "/summary":
                print(session.session_summary())
                continue
            if line == "/specialists":
                print(session.explain_selection() or "No specialists engaged yet.")
                continue
            if line.startswith("/resume"):
                parts = line.split(" ", 1)
                print(session.resume(parts[1] if len(parts) > 1 else ""))
                continue
            if line.startswith("/repo "):
                print(session.attach_repository(line.split(" ", 1)[1]))
                continue
            if line.startswith("/new "):
                last_submission = session.new_goal(line.split(" ", 1)[1])
                print(f"{PRIME_NAME}: {session.history[-1].text}")
                continue
            last_submission = session.say(line)
            print(f"{PRIME_NAME}: {session.history[-1].text}")
    finally:
        await platform.stop()
    return 0


def main() -> int:
    return asyncio.run(_repl())


if __name__ == "__main__":
    sys.exit(main())
