"""In-process reference implementation of the :class:`RunStore` protocol.

Holds the live :class:`WorkflowRun` objects for the process lifetime. The
save-before-act discipline still applies — callers save on every transition —
so swapping in the Phase 3 persistent backend (which serializes state and
survives crashes) changes durability, not call sites.
"""

from __future__ import annotations

from jeevs.workflow.engine import RunStatus, WorkflowRun

_TERMINAL = frozenset({RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED})


class UnknownRunError(KeyError):
    """Requested run id has never been saved to this store."""


class InMemoryRunStore:
    """Dict-backed run store; authoritative object per run id."""

    def __init__(self) -> None:
        self._runs: dict[str, WorkflowRun] = {}

    async def save(self, run: WorkflowRun) -> None:
        self._runs[run.run_id] = run

    async def load(self, run_id: str) -> WorkflowRun:
        try:
            return self._runs[run_id]
        except KeyError:
            raise UnknownRunError(run_id) from None

    async def list_active(self) -> list[str]:
        return [rid for rid, run in self._runs.items() if run.status not in _TERMINAL]
