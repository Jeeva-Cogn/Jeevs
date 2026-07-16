"""Real local providers — implemented only where locally verifiable.

Filesystem (workspace-jailed), terminal (governed subprocess), git, the
Python toolchain, docker (via CLI; health reflects daemon absence), and the
artifact store are real. Cloud/remote providers stay contracts with test
fakes until their environments exist — see ``interfaces.py``.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from jeevs.plugins.interfaces import ProviderResult

_OUTPUT_LIMIT = 20_000  # captured output bound per run


def _bounded(text: str) -> str:
    if len(text) <= _OUTPUT_LIMIT:
        return text
    return text[:_OUTPUT_LIMIT] + f"\n… [{len(text) - _OUTPUT_LIMIT} chars truncated]"


class WorkspaceFilesystem:
    """FilesystemProvider jailed to one workspace root; escape attempts are

    errors, not exceptions swallowed elsewhere (SEC-5 path jailing)."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _resolve(self, path: str) -> Path | None:
        candidate = (self._root / path).resolve()
        return candidate if candidate.is_relative_to(self._root) else None

    async def read(self, path: str) -> ProviderResult:
        target = self._resolve(path)
        if target is None:
            return ProviderResult(False, f"read {path}", "path escapes the workspace")
        try:
            content = target.read_text(encoding="utf-8")
        except OSError as exc:
            return ProviderResult(False, f"read {path}", str(exc))
        return ProviderResult(True, f"read {path}", f"{len(content)} chars",
                              output=_bounded(content))

    async def write(self, path: str, content: str) -> ProviderResult:
        target = self._resolve(path)
        if target is None:
            return ProviderResult(False, f"write {path}", "path escapes the workspace")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except OSError as exc:
            return ProviderResult(False, f"write {path}", str(exc))
        return ProviderResult(True, f"write {path}", f"{len(content)} chars written")

    async def listdir(self, path: str) -> ProviderResult:
        target = self._resolve(path)
        if target is None:
            return ProviderResult(False, f"listdir {path}", "path escapes the workspace")
        if not target.is_dir():
            return ProviderResult(False, f"listdir {path}", "not a directory")
        names = sorted(p.name for p in target.iterdir())
        return ProviderResult(True, f"listdir {path}", f"{len(names)} entries",
                              data={"entries": names})


class LocalTerminal:
    """TerminalProvider: argument vectors only, workspace cwd, explicit

    timeout, bounded output. There is no shell=True path in this class."""

    def __init__(self, workdir: Path, default_timeout_seconds: float = 120.0) -> None:
        self._workdir = workdir
        self._default_timeout = default_timeout_seconds

    async def run(self, argv: tuple[str, ...], *,
                  timeout_seconds: float | None = None) -> ProviderResult:
        if not argv:
            return ProviderResult(False, "run", "empty argument vector")
        action = " ".join(argv)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=self._workdir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except (OSError, FileNotFoundError) as exc:
            return ProviderResult(False, action, f"could not start: {exc}")
        try:
            async with asyncio.timeout(timeout_seconds or self._default_timeout):
                stdout, _ = await process.communicate()
        except TimeoutError:
            process.kill()
            await process.wait()
            return ProviderResult(False, action, "timed out")
        output = _bounded(stdout.decode(errors="replace"))
        ok = process.returncode == 0
        return ProviderResult(
            ok, action, f"exit {process.returncode}", output=output,
            data={"returncode": process.returncode},
        )


class LocalGit:
    """GitProvider over the terminal — every operation a real git run."""

    def __init__(self, terminal: LocalTerminal) -> None:
        self._terminal = terminal

    async def status(self) -> ProviderResult:
        return await self._terminal.run(("git", "status", "--porcelain"))

    async def stage(self, paths: tuple[str, ...]) -> ProviderResult:
        return await self._terminal.run(("git", "add", "--", *paths))

    async def commit(self, message: str) -> ProviderResult:
        return await self._terminal.run(("git", "commit", "-m", message))

    async def diff_stat(self) -> ProviderResult:
        return await self._terminal.run(("git", "diff", "--stat", "HEAD"))


class PythonToolchain:
    """PythonToolchainProvider over the terminal: pytest/ruff/mypy runs."""

    def __init__(self, terminal: LocalTerminal) -> None:
        self._terminal = terminal

    async def pytest(self, target: str) -> ProviderResult:
        return await self._terminal.run(("python3", "-m", "pytest", target, "-q"))

    async def ruff(self, target: str) -> ProviderResult:
        return await self._terminal.run(("python3", "-m", "ruff", "check", target))

    async def mypy(self, target: str) -> ProviderResult:
        return await self._terminal.run(("python3", "-m", "mypy", target))


class DockerCli:
    """DockerProvider via the docker CLI; absence of the binary/daemon shows

    up as failed results the health tracker records — never a crash."""

    def __init__(self, terminal: LocalTerminal) -> None:
        self._terminal = terminal

    @staticmethod
    def available() -> bool:
        return shutil.which("docker") is not None

    async def build(self, tag: str, context: str) -> ProviderResult:
        return await self._terminal.run(("docker", "build", "-t", tag, context))

    async def run(self, image: str, argv: tuple[str, ...]) -> ProviderResult:
        return await self._terminal.run(("docker", "run", "--rm", image, *argv))


class LocalArtifactStore:
    """ArtifactStoreProvider under the runtime state directory."""

    def __init__(self, root: Path) -> None:
        self._fs = WorkspaceFilesystem(root)
        root.mkdir(parents=True, exist_ok=True)

    async def put(self, name: str, content: str) -> ProviderResult:
        return await self._fs.write(name, content)

    async def get(self, name: str) -> ProviderResult:
        return await self._fs.read(name)

    async def list_artifacts(self, prefix: str) -> ProviderResult:
        return await self._fs.listdir(prefix or ".")
