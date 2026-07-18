"""Daily Prime: launch, attach a repo, set a goal, read the summary.

The everyday flow — one launcher call, a repository attached as context, a goal
given to Prime, and a concise session recap. Runs keyless (no model needed to
demonstrate the interaction shape).

    python -m examples.prime_daily
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.interface import launch_prime

    prime = await launch_prime()
    try:
        # Attach this repository as Prime's working context (contextpack).
        repo = Path(__file__).resolve().parents[1]
        ctx = prime.session.attach_repository(repo, token_budget=60_000)

        # Give Prime a goal that uses the repository context.
        prime.session.say("Summarize the certification tooling",
                          include_repository=True)

        summary = prime.session.session_summary()
        result = {
            "repo_files": ctx["files"],
            "repo_modules": ctx["modules"],
            "redacted_files": ctx["redacted_files"],
            "goals": summary["goals"],
            "status": prime.status_line(),
        }
    finally:
        await prime.aclose()

    print(f"attached {result['repo_files']} files "
          f"({result['repo_modules']} modules); goals={result['goals']}; "
          f"{result['status']}")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
