"""Memory: write records and recall them by subject and kind.

    python -m examples.memory_recall
"""

from __future__ import annotations

from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.memory import (
        InMemoryMemoryStore,
        MemoryKind,
        MemoryQuery,
        MemoryRecord,
    )

    store = InMemoryMemoryStore()
    await store.write(MemoryRecord(
        kind=MemoryKind.SEMANTIC, subject="acme-web",
        content="Uses Flutter for the mobile client.", source="example",
        confidence=0.9))
    await store.write(MemoryRecord(
        kind=MemoryKind.SEMANTIC, subject="acme-web",
        content="Backend is FastAPI on Postgres.", source="example",
        confidence=0.8))
    await store.write(MemoryRecord(
        kind=MemoryKind.EPISODIC, subject="other",
        content="Unrelated.", source="example"))

    recalled = await store.recall(MemoryQuery(
        kinds=(MemoryKind.SEMANTIC,), subject="acme-web", limit=10))
    result = {"recalled": len(recalled),
              "subjects": sorted({r.subject for r in recalled})}
    print(f"recalled {len(recalled)} semantic records for acme-web")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
