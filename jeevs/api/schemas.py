"""Request/response models for the control plane — the API's typed surface.

Pydantic models, so FastAPI validates input and documents every route in
the generated OpenAPI schema. Responses are plain dicts assembled by the
platform (reports, dashboards, inventories are already JSON-safe there);
these models cover request bodies and the small, stable response shapes
worth pinning.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class WorkItemIn(BaseModel):
    specialist_id: str = Field(..., description="Target specialist id")
    item_id: str = Field(..., description="Unique step id within the objective")
    description: str = Field(..., description="The work order for this step")
    depends_on: tuple[str, ...] = ()
    risk: str = Field("medium", description="low | medium | high | critical")


class ObjectiveIn(BaseModel):
    statement: str = Field(..., min_length=1)
    success_criteria: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    project: str = ""
    work_items: tuple[WorkItemIn, ...] = ()
    session_id: str = ""


class SubmissionAccepted(BaseModel):
    submission_id: str
    state: str
    directive_id: str | None = None


class EscalationResolutionIn(BaseModel):
    approved: bool
    note: str = ""


class KeyIssueIn(BaseModel):
    name: str = Field(..., min_length=1)
    scopes: tuple[str, ...] = Field(..., min_length=1)


class KeyIssued(BaseModel):
    key_id: str
    token: str = Field(..., description="Shown once; store it now")
    scopes: tuple[str, ...]


class SecretIn(BaseModel):
    name: str
    value: str = Field(..., min_length=1)
    environment: str = "default"
    provider: str = ""


class SettingsIn(BaseModel):
    scope: str
    scope_id: str = "global"
    values: dict[str, object]


class ProjectIn(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""
    repository: str = ""
    workspace_id: str = ""
    tags: tuple[str, ...] = ()


class WorkspaceIn(BaseModel):
    name: str = Field(..., min_length=1)


class SessionIn(BaseModel):
    project_id: str


class CheckpointIn(BaseModel):
    payload: dict[str, object]
