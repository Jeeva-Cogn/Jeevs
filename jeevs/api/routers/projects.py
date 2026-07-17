"""Project, workspace, and session routes.

Projects and workspaces are ``manage`` to create, ``read`` to list.
Sessions are the ``execute``-scoped interaction contexts directives attach
to; checkpoint and recover are how a client survives a disconnect —
``execute`` writes a checkpoint, ``read`` recovers the latest.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from jeevs.api.schemas import CheckpointIn, ProjectIn, SessionIn, WorkspaceIn
from jeevs.api.security import get_platform, require
from jeevs.platform import Identity, JeevsPlatform, ManagerError

router = APIRouter(tags=["projects"])


# -- projects -------------------------------------------------------------------

@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        record = await platform.projects.create(
            body.name, description=body.description, repository=body.repository,
            workspace_id=body.workspace_id, tags=body.tags,
        )
    except ManagerError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await platform.audit.record(actor=identity.name, action="project.create",
                                resource=record["project_id"], outcome="created")
    return record


@router.get("/projects")
async def list_projects(
    include_archived: bool = False,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"projects": await platform.projects.list(
        include_archived=include_archived)}


@router.get("/projects/{project_id}")
async def get_project(
    project_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        return await platform.projects.get(project_id)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/projects/{project_id}/archive")
async def archive_project(
    project_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        record = await platform.projects.archive(project_id)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    await platform.audit.record(actor=identity.name, action="project.archive",
                                resource=project_id, outcome="archived")
    return record


# -- workspaces -----------------------------------------------------------------

@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    body: WorkspaceIn,
    platform: JeevsPlatform = Depends(get_platform),
    identity: Identity = Depends(require("manage")),
) -> dict:
    try:
        record = await platform.workspaces.create(body.name)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await platform.audit.record(actor=identity.name, action="workspace.create",
                                resource=record["workspace_id"], outcome="created")
    return record


@router.get("/workspaces")
async def list_workspaces(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"workspaces": await platform.workspaces.list()}


# -- sessions -------------------------------------------------------------------

@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_session(
    body: SessionIn,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("execute")),
) -> dict:
    return await platform.sessions.create(body.project_id)


@router.get("/sessions")
async def list_sessions(
    open_only: bool = False,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"sessions": await platform.sessions.list(open_only=open_only)}


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        return await platform.sessions.get(session_id)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/sessions/{session_id}/checkpoint")
async def checkpoint_session(
    session_id: str,
    body: CheckpointIn,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("execute")),
) -> dict:
    try:
        return await platform.sessions.checkpoint(session_id, body.payload)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/sessions/{session_id}/recover")
async def recover_session(
    session_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        return await platform.sessions.recover(session_id)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/sessions/{session_id}/close")
async def close_session(
    session_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("execute")),
) -> dict:
    try:
        return await platform.sessions.close(session_id)
    except ManagerError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
