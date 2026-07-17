"""Escalation routes — the operator's decision surface.

When Prime escalates (a plan needs approval, a budget extension, a risk
ruling), work pauses until the operator settles it. Reading pending
escalations needs ``read``; resolving one needs ``execute`` — and the
resolver recorded is the *human key's* name, never Prime, so the OS's
SelfResolutionError guard and the audit trail both see a real external
authority.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from jeevs.api.schemas import EscalationResolutionIn
from jeevs.api.security import get_platform, require
from jeevs.platform import Identity, JeevsPlatform
from jeevs.prime import SelfResolutionError, UnknownEscalationError

router = APIRouter(prefix="/escalations", tags=["escalations"])


@router.get("")
async def pending(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"escalations": platform.pending_escalations()}


@router.post("/{escalation_id}/resolve")
async def resolve(
    escalation_id: str,
    body: EscalationResolutionIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("execute")),
) -> dict:
    resolver = f"operator:{identity.name}"
    try:
        resolved = platform.resolve_escalation(
            escalation_id, approved=body.approved,
            resolver=resolver, note=body.note,
        )
    except UnknownEscalationError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except SelfResolutionError as exc:  # pragma: no cover — resolver is a key
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    await platform.audit.record(
        actor=identity.name, action="escalation.resolve",
        resource=escalation_id,
        outcome="approved" if body.approved else "rejected",
        detail=body.note[:200],
    )
    return resolved
