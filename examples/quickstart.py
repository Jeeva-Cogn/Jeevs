"""Quickstart: boot a keyless Jeevs platform and read its health.

No API key needed — reads work without a model backend. This is the smallest
end-to-end "it runs" check.

    python -m examples.quickstart
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.platform import JeevsPlatform

    with tempfile.TemporaryDirectory() as tmp:
        platform = JeevsPlatform(state_dir=Path(tmp))
        await platform.start()
        try:
            health = platform.prime.health()
            result = {
                "started": platform.started,
                "backend": platform.backend_name,
                "prime_status": health.status.value,
                "specialists": len(platform.implementations.implemented_ids()),
            }
        finally:
            await platform.stop()

    print(f"platform started on {result['backend']} backend; "
          f"prime={result['prime_status']}; "
          f"{result['specialists']} specialists bound")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
