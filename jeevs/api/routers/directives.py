"""Directive routes — submit work to Prime, track it, read its report.

Submitting a directive is the platform's core ``execute`` operation and
requires the ``execute`` scope. Prime runs it as a background task; the
route returns immediately with a submission id the client polls (or
streams, via the events endpoint). Building the objective goes through the
organization's ``work_item_for`` so every step is tagged, classed, gated,
and budgeted exactly as Prime's planner expects — the API never
hand-constructs OS internals.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from jeevs.api.schemas import ObjectiveIn, SubmissionAccepted
from jeevs.api.security import get_platform, require
from jeevs.governance import RiskLevel
from jeevs.organization import work_item_for
from jeevs.platform import Identity, JeevsPlatform
from jeevs.prime import Objective

router = APIRouter(prefix="/directives", tags=["directives"])

# 422 as a literal: the named constant was renamed across the supported
# FastAPI range (…_UNPROCESSABLE_ENTITY deprecated for …_CONTENT), so the
# integer is the one spelling that is correct everywhere.
_HTTP_422 = 422

_RISK = {r.name.lower(): r for r in RiskLevel}


def _build_objective(platform: JeevsPlatform, body: ObjectiveIn) -> Objective:
    items = []
    seen: set[str] = set()
    for item in body.work_items:
        if item.item_id in seen:
            raise HTTPException(
                _HTTP_422,
                f"duplicate work item id {item.item_id!r}",
            )
        seen.add(item.item_id)
        risk = _RISK.get(item.risk.lower())
        if risk is None:
            raise HTTPException(
                _HTTP_422,
                f"invalid risk {item.risk!r}; valid: {', '.join(_RISK)}",
            )
        try:
            # work_item_for looks up the spec (KeyError on an unknown
            # specialist) and validates dependency wiring.
            items.append(work_item_for(
                platform.org, item.specialist_id, item.item_id,
                item.description, depends_on=item.depends_on, risk=risk,
            ))
        except KeyError as exc:
            raise HTTPException(
                _HTTP_422, str(exc),
            ) from exc
    return Objective(
        statement=body.statement,
        success_criteria=body.success_criteria,
        constraints=body.constraints,
        work_items=tuple(items),
        project=body.project,
    )


@router.post("", response_model=SubmissionAccepted,
             status_code=status.HTTP_202_ACCEPTED)
async def submit(
    body: ObjectiveIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("execute")),
) -> SubmissionAccepted:
    objective = _build_objective(platform, body)
    if body.session_id:
        try:
            await platform.sessions.attach_directive(body.session_id, "pending")
        except Exception as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    submission = platform.submit(objective, session_id=body.session_id)
    if body.session_id:
        await platform.sessions.attach_directive(
            body.session_id, submission.submission_id)
    await platform.audit.record(
        actor=identity.name, action="directive.submit",
        resource=submission.submission_id, outcome="accepted",
        detail=body.statement[:200],
    )
    return SubmissionAccepted(submission_id=submission.submission_id,
                              state="running")


@router.get("")
async def list_submissions(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"submissions": [
        platform.submission_status(sid) for sid in platform.submissions
    ]}


@router.get("/{submission_id}")
async def get_status(
    submission_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        return platform.submission_status(submission_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.get("/{submission_id}/report")
async def get_report(
    submission_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        report = platform.submission_report(submission_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    if report is None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "directive has not concluded yet")
    return report
