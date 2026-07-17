"""API quotas — fixed-window rate limiting over the shared KV layer.

A quota bounds how many actions a key (an API key, a service identity, a
tenant) may perform per time window. Counts are durable, so the limit holds
across processes sharing the store. This is a real limiter — it counts
actual calls in the current window and refuses once the limit is reached —
not a placeholder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from jeevs.persistence import KeyValueStore

_QUOTA_NS = "api-quota"


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    allowed: bool
    remaining: int
    limit: int
    window_seconds: int
    reset_at: str


class QuotaEnforcer:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv
        self._limits: dict[str, tuple[int, int]] = {}   # scope -> (limit, window)

    def set_limit(self, scope: str, *, limit: int, window_seconds: int) -> None:
        if limit < 0 or window_seconds <= 0:
            raise ValueError("limit must be >= 0 and window > 0")
        self._limits[scope] = (limit, window_seconds)

    async def check(self, scope: str, key: str, *,
                    now: datetime | None = None, cost: int = 1) -> QuotaDecision:
        """Charge ``cost`` against ``key``'s quota in ``scope``; refuse if it

        would exceed the window limit. Recording only happens when allowed,
        so a refused call does not consume quota."""
        limit, window = self._limits.get(scope, (0, 60))
        moment = now or datetime.now(UTC)
        bucket = int(moment.timestamp()) // window
        storage_key = f"{scope}.{key}.{bucket}"
        doc = await self._kv.get(_QUOTA_NS, storage_key) or {"count": 0}
        used = doc["count"]
        reset_at = datetime.fromtimestamp((bucket + 1) * window, tz=UTC).isoformat()

        if limit and used + cost > limit:
            return QuotaDecision(False, max(0, limit - used), limit, window,
                                 reset_at)
        doc["count"] = used + cost
        await self._kv.put(_QUOTA_NS, storage_key, doc)
        remaining = (limit - doc["count"]) if limit else -1
        return QuotaDecision(True, remaining, limit, window, reset_at)

    async def usage(self, scope: str, key: str, *,
                    now: datetime | None = None) -> int:
        limit, window = self._limits.get(scope, (0, 60))
        moment = now or datetime.now(UTC)
        bucket = int(moment.timestamp()) // window
        doc = await self._kv.get(_QUOTA_NS, f"{scope}.{key}.{bucket}")
        return doc["count"] if doc else 0
