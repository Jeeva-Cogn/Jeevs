"""Project, workspace, and session management — the control plane's nouns.

- A **workspace** is an isolated working directory (created on disk under
  the platform root) plus its settings scope. Specialist capability kits
  are jailed to a workspace by construction.
- A **project** is a unit of engineering work: name, repository, owning
  workspace, tags — the scope directives and sessions attach to.
- A **session** is one operator interaction context: it belongs to a
  project, accumulates the directives submitted through it, and carries
  **checkpoints** — versioned recovery points written by the client (or
  the CLI) so an interrupted session resumes from its last known state
  rather than from nothing.

All state lives in the persistence layer; identifiers follow the KV naming
rule so no name can escape its namespace.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jeevs.persistence import KeyValueStore

_PROJECTS_NS = "projects"
_WORKSPACES_NS = "workspaces"
_SESSIONS_NS = "sessions"
_CHECKPOINTS_NS = "checkpoints"

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


class ManagerError(ValueError):
    """Unknown ids, duplicate names, invalid slugs, closed sessions."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def slugify(name: str) -> str:
    slug = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", name.lower())).strip("-")
    if not _SLUG.match(slug):
        raise ManagerError(f"cannot derive a valid id from {name!r}")
    return slug


class WorkspaceManager:
    def __init__(self, kv: KeyValueStore, root: Path) -> None:
        self._kv = kv
        self._root = Path(root)

    async def create(self, name: str) -> dict[str, Any]:
        workspace_id = slugify(name)
        if await self._kv.get(_WORKSPACES_NS, workspace_id) is not None:
            raise ManagerError(f"workspace {workspace_id!r} already exists")
        path = self._root / workspace_id
        path.mkdir(parents=True, exist_ok=True)
        record = {
            "workspace_id": workspace_id,
            "name": name,
            "path": str(path),
            "created_at": _now(),
        }
        await self._kv.put(_WORKSPACES_NS, workspace_id, record)
        return record

    async def get(self, workspace_id: str) -> dict[str, Any]:
        record = await self._kv.get(_WORKSPACES_NS, workspace_id)
        if record is None:
            raise ManagerError(f"no workspace {workspace_id!r}")
        return record

    async def list(self) -> list[dict[str, Any]]:
        return [await self.get(k) for k in await self._kv.keys(_WORKSPACES_NS)]

    async def path(self, workspace_id: str) -> Path:
        return Path((await self.get(workspace_id))["path"])


class ProjectManager:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def create(self, name: str, *, description: str = "",
                     repository: str = "", workspace_id: str = "",
                     tags: tuple[str, ...] = ()) -> dict[str, Any]:
        project_id = slugify(name)
        if await self._kv.get(_PROJECTS_NS, project_id) is not None:
            raise ManagerError(f"project {project_id!r} already exists")
        record = {
            "project_id": project_id,
            "name": name,
            "description": description,
            "repository": repository,
            "workspace_id": workspace_id,
            "tags": list(tags),
            "status": "active",
            "created_at": _now(),
        }
        await self._kv.put(_PROJECTS_NS, project_id, record)
        return record

    async def get(self, project_id: str) -> dict[str, Any]:
        record = await self._kv.get(_PROJECTS_NS, project_id)
        if record is None:
            raise ManagerError(f"no project {project_id!r}")
        return record

    async def list(self, *, include_archived: bool = False) -> list[dict[str, Any]]:
        rows = []
        for key in await self._kv.keys(_PROJECTS_NS):
            record = await self.get(key)
            if include_archived or record["status"] == "active":
                rows.append(record)
        return rows

    async def archive(self, project_id: str) -> dict[str, Any]:
        record = await self.get(project_id)
        record["status"] = "archived"
        record["archived_at"] = _now()
        await self._kv.put(_PROJECTS_NS, project_id, record)
        return record


class SessionManager:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def create(self, project_id: str) -> dict[str, Any]:
        session_id = uuid.uuid4().hex[:16]
        record = {
            "session_id": session_id,
            "project_id": project_id,
            "status": "open",
            "created_at": _now(),
            "directives": [],
            "checkpoint_count": 0,
        }
        await self._kv.put(_SESSIONS_NS, session_id, record)
        return record

    async def get(self, session_id: str) -> dict[str, Any]:
        record = await self._kv.get(_SESSIONS_NS, session_id)
        if record is None:
            raise ManagerError(f"no session {session_id!r}")
        return record

    async def list(self, *, open_only: bool = False) -> list[dict[str, Any]]:
        rows = []
        for key in await self._kv.keys(_SESSIONS_NS):
            record = await self.get(key)
            if not open_only or record["status"] == "open":
                rows.append(record)
        return rows

    async def attach_directive(self, session_id: str,
                               submission_id: str) -> None:
        record = await self.get(session_id)
        record["directives"].append(submission_id)
        await self._kv.put(_SESSIONS_NS, session_id, record)

    async def checkpoint(self, session_id: str,
                         payload: dict[str, Any]) -> dict[str, Any]:
        """Write a versioned recovery point; rejects closed sessions."""
        record = await self.get(session_id)
        if record["status"] != "open":
            raise ManagerError(f"session {session_id!r} is closed")
        version = record["checkpoint_count"] + 1
        checkpoint = {
            "session_id": session_id,
            "version": version,
            "payload": payload,
            "created_at": _now(),
        }
        await self._kv.put(_CHECKPOINTS_NS,
                           f"{session_id}.{version:06d}", checkpoint)
        record["checkpoint_count"] = version
        await self._kv.put(_SESSIONS_NS, session_id, record)
        return checkpoint

    async def recover(self, session_id: str) -> dict[str, Any]:
        """The session plus its latest checkpoint — what a reconnecting

        client needs to resume."""
        record = await self.get(session_id)
        latest: dict[str, Any] | None = None
        version = record["checkpoint_count"]
        if version:
            latest = await self._kv.get(_CHECKPOINTS_NS,
                                        f"{session_id}.{version:06d}")
        return {"session": record, "checkpoint": latest}

    async def close(self, session_id: str) -> dict[str, Any]:
        record = await self.get(session_id)
        record["status"] = "closed"
        record["closed_at"] = _now()
        await self._kv.put(_SESSIONS_NS, session_id, record)
        return record
