"""The project workspace — durable ground truth for one delivery.

Every project gets a directory tree the whole lifecycle writes through:

    <root>/<project-id>/
        src/              the delivered source tree
        artifacts/        PRD, design, plans, reports (JSON/Markdown)
        logs/delivery.log the append-only delivery log
        checkpoints/      numbered phase checkpoints (resume support)
        timeline.jsonl    the append-only event timeline
        context.json      the current delivery context snapshot

Rules:

- Paths are confined: a source or artifact path that escapes the workspace
  (absolute, or ``..``) raises :class:`WorkspaceError` — specialists cannot
  write outside the project.
- The timeline and log are append-only; nothing rewrites history.
- Checkpoints are numbered and immutable once written; ``latest_checkpoint``
  is how a resumed delivery finds where it left off.
- Git integration is honest: ``commit`` returns the real commit hash, or
  ``None`` with the reason logged when git is unavailable — it never
  pretends a commit exists.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class WorkspaceError(RuntimeError):
    """A workspace invariant would be violated (path escape, bad state)."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ProjectWorkspace:
    """Filesystem workspace for one project delivery."""

    def __init__(self, root: Path | str, project_id: str) -> None:
        if not project_id or any(sep in project_id for sep in ("/", "\\", "..")):
            raise WorkspaceError(f"invalid project id: {project_id!r}")
        self.project_id = project_id
        self.root = Path(root) / project_id
        self.src = self.root / "src"
        self.artifacts_dir = self.root / "artifacts"
        self.logs_dir = self.root / "logs"
        self.checkpoints_dir = self.root / "checkpoints"
        for directory in (self.src, self.artifacts_dir, self.logs_dir,
                          self.checkpoints_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self._timeline = self.root / "timeline.jsonl"
        self._context = self.root / "context.json"
        self._log = self.logs_dir / "delivery.log"

    # -- confined writes -----------------------------------------------------

    def _confine(self, base: Path, relpath: str) -> Path:
        candidate = (base / relpath).resolve()
        if not candidate.is_relative_to(base.resolve()):
            raise WorkspaceError(
                f"path {relpath!r} escapes the workspace {base.name}/ tree"
            )
        return candidate

    def write_source(self, relpath: str, content: str) -> Path:
        """Write one source file under ``src/``; parents are created."""
        target = self._confine(self.src, relpath)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def write_artifact(self, name: str, content: str) -> Path:
        target = self._confine(self.artifacts_dir, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def write_json_artifact(self, name: str, data: dict[str, Any]) -> Path:
        return self.write_artifact(name, json.dumps(data, indent=2) + "\n")

    def source_files(self) -> tuple[Path, ...]:
        return tuple(sorted(
            p for p in self.src.rglob("*") if p.is_file()
        ))

    # -- append-only records -------------------------------------------------

    def log(self, line: str) -> None:
        with self._log.open("a", encoding="utf-8") as handle:
            handle.write(f"{_now()} {line}\n")

    def record(self, name: str, payload: dict[str, Any] | None = None) -> None:
        """Append one timeline event; sequence numbers are monotonic."""
        entry = {
            "sequence": self._next_sequence(),
            "at": _now(),
            "name": name,
            "payload": payload or {},
        }
        with self._timeline.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def timeline(self) -> tuple[dict[str, Any], ...]:
        if not self._timeline.exists():
            return ()
        return tuple(
            json.loads(line)
            for line in self._timeline.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )

    def _next_sequence(self) -> int:
        events = self.timeline()
        return (events[-1]["sequence"] + 1) if events else 1

    # -- context and checkpoints ---------------------------------------------

    def save_context(self, context: dict[str, Any]) -> None:
        self._context.write_text(
            json.dumps({"saved_at": _now(), **context}, indent=2) + "\n",
            encoding="utf-8",
        )

    def load_context(self) -> dict[str, Any] | None:
        if not self._context.exists():
            return None
        loaded: dict[str, Any] = json.loads(
            self._context.read_text(encoding="utf-8")
        )
        return loaded

    def save_checkpoint(self, name: str, state: dict[str, Any]) -> Path:
        """Write the next numbered checkpoint; existing ones are immutable."""
        number = len(self.list_checkpoints()) + 1
        target = self.checkpoints_dir / f"{number:03d}-{name}.json"
        if target.exists():
            raise WorkspaceError(f"checkpoint {target.name} already exists")
        target.write_text(
            json.dumps({"checkpoint": name, "saved_at": _now(), "state": state},
                       indent=2) + "\n",
            encoding="utf-8",
        )
        return target

    def list_checkpoints(self) -> tuple[Path, ...]:
        return tuple(sorted(self.checkpoints_dir.glob("[0-9][0-9][0-9]-*.json")))

    def latest_checkpoint(self) -> dict[str, Any] | None:
        checkpoints = self.list_checkpoints()
        if not checkpoints:
            return None
        loaded: dict[str, Any] = json.loads(
            checkpoints[-1].read_text(encoding="utf-8")
        )
        return loaded

    # -- git (honest best-effort) --------------------------------------------

    async def commit(self, message: str) -> str | None:
        """Commit the workspace state; returns the commit hash, or ``None``
        (with the reason logged) when git is unavailable or nothing changed."""
        if shutil.which("git") is None:
            self.log(f"git commit skipped ({message!r}): git is not installed")
            return None
        if not (self.root / ".git").exists():
            init = await self._git("init", "-q")
            if init != 0:
                self.log(f"git commit skipped ({message!r}): git init failed")
                return None
        await self._git("add", "-A")
        rc = await self._git(
            "-c", "user.name=Jeevs Delivery", "-c", "user.email=delivery@jeevs.local",
            "commit", "-q", "-m", message,
        )
        if rc != 0:
            self.log(f"git commit skipped ({message!r}): nothing to commit "
                     "or commit failed")
            return None
        process = await asyncio.create_subprocess_exec(
            "git", "rev-parse", "HEAD", cwd=self.root,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await process.communicate()
        commit_hash = stdout.decode().strip() or None
        if commit_hash:
            self.log(f"git commit {commit_hash[:12]}: {message}")
        return commit_hash

    async def _git(self, *args: str) -> int:
        process = await asyncio.create_subprocess_exec(
            "git", *args, cwd=self.root,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        return await process.wait()
