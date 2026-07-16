"""Shared procedure machinery — the anti-duplication layer.

Every helper here exists because two or more procedures would otherwise
repeat it. Procedures stay distinctive (their capabilities, artifacts, and
claims); the mechanics of delivering artifacts and converting tool runs
into spec-conformant evidence live once.
"""

from __future__ import annotations

from typing import Any

from jeevs.agents.base import EvidenceRecord, WorkContext
from jeevs.agents.capabilities import ToolRun
from jeevs.verification import EvidenceKind


class ProcedureFailure(RuntimeError):
    """The work could not be completed honestly; the attempt fails with

    this reason (Prime retries or reports per its own rules)."""


async def deliver(
    work: WorkContext, *, artifact: str, purpose: str,
    inputs: dict[str, Any] | None = None,
    max_output_tokens: int | None = None,
) -> str:
    """Produce one generated artifact through cognition and register it."""
    payload = dict(inputs or {})
    payload.setdefault("dependency_outputs", _relevant_results(work))
    content = await work.generate(
        purpose, inputs=payload, max_output_tokens=max_output_tokens
    )
    work.add_artifact(artifact, content)
    return content


def _relevant_results(work: WorkContext) -> dict[str, Any]:
    """Upstream artifacts only — never full step outputs, never history."""
    return {
        step_id: output.get("result", {})
        for step_id, output in work.dependency_outputs.items()
    }


def evidence_for(work: WorkContext, run: ToolRun) -> EvidenceRecord:
    """Turn a tool run into evidence conforming to the spec's declared kinds.

    If the run's native kind is declared, use it directly; otherwise, when
    FILE is declared, capture the run output as an evidence artifact (the
    verification design: the artifact carries the full observation). Any
    other combination is a spec/procedure mismatch and fails loudly.
    """
    work.capability_calls += 1
    declared = set(work.spec.evidence)
    if run.evidence_kind in declared:
        return EvidenceRecord(run.evidence_kind, run.summary, run.command)
    if EvidenceKind.FILE in declared:
        name = f"evidence/{len(work.product.artifacts) + 1:02d}-{run.evidence_kind.value}.txt"
        work.add_artifact(name, f"$ {run.command}\n{run.output or run.summary}")
        return EvidenceRecord(EvidenceKind.FILE, run.summary, f"artifact:{name}")
    raise ProcedureFailure(
        f"{work.spec.specialist_id}: tool evidence kind {run.evidence_kind.value!r} "
        f"cannot conform to declared kinds {sorted(k.value for k in declared)}"
    )


def claim_run(work: WorkContext, claim: str, run: ToolRun) -> ToolRun:
    """Back ``claim`` with a tool run — or fail the attempt if the run failed.

    A failed verification is never absorbed: the procedure stops with the
    tool's own summary as the reason (never-bypass-verification, enforced).
    """
    record = evidence_for(work, run)
    if not run.ok:
        raise ProcedureFailure(f"{claim} — FAILED: {run.summary}")
    work.claim(claim, record)
    return run


def claim_artifact(work: WorkContext, claim: str, artifact: str, summary: str) -> None:
    """Back ``claim`` with an artifact this procedure produced (FILE kind)."""
    work.claim(claim, work.evidence_from_artifact(artifact, summary))


def input_or_fail(work: WorkContext, description: str) -> str:
    """The work order is the step's input contract; an empty one is a

    planning defect surfaced honestly, never guessed around."""
    if not work.work_order.strip():
        raise ProcedureFailure(f"missing input: {description}")
    return work.work_order
