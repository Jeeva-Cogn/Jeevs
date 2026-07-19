"""Self-review — Prime reviews the delivered workspace before sign-off.

A :class:`ReviewBoard` holds one :class:`ReviewRunner` per review kind
(lint, tests, security, performance, documentation, architecture) and runs
them against the real workspace. Honesty is structural:

- Every :class:`ReviewResult` carries ``executed``; a runner that could not
  run reports ``executed=False`` and never passes.
- A kind with no registered runner is reported in
  :attr:`ReviewReport.missing` — the final report says "not reviewed",
  never "passed".
- :class:`CommandReviewRunner` runs a real command in the workspace and its
  verdict is the real exit code; the captured output is the evidence.
- The hermetic runners (:class:`PythonSyntaxLintRunner`,
  :class:`StaticSecurityScanRunner`, :class:`DocumentationPresenceRunner`)
  perform exactly the check they name — a syntax lint is reported as a
  syntax lint, not as a full static analysis.

Fix-and-retest is the director's loop: failures become fix objectives
through the planner, and only the failed kinds re-run.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from jeevs.delivery.workspace import ProjectWorkspace


class ReviewKind(StrEnum):
    LINT = "lint"
    TESTS = "tests"
    SECURITY = "security"
    PERFORMANCE = "performance"
    DOCUMENTATION = "documentation"
    ARCHITECTURE = "architecture"


@dataclass(frozen=True, slots=True)
class ReviewResult:
    """One review's honest outcome.

    ``executed`` is False when the review could not actually run (missing
    tool, no files to review) — such a result never counts as passed.
    """

    kind: ReviewKind
    passed: bool
    summary: str
    details: str = ""
    evidence: str = ""             # command line / file list the verdict rests on
    executed: bool = True
    duration_seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "passed": self.passed,
                "summary": self.summary, "details": self.details,
                "evidence": self.evidence, "executed": self.executed,
                "duration_seconds": self.duration_seconds}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewResult:
        return cls(
            kind=ReviewKind(str(data["kind"])), passed=bool(data["passed"]),
            summary=str(data["summary"]), details=str(data.get("details", "")),
            evidence=str(data.get("evidence", "")),
            executed=bool(data.get("executed", True)),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
        )


class ReviewRunner(Protocol):
    """One review over the workspace. ``kind`` names what it checks."""

    kind: ReviewKind

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult: ...


@dataclass(frozen=True, slots=True)
class ReviewReport:
    """The board's verdict: results for every runner, plus what was not
    reviewed at all."""

    results: tuple[ReviewResult, ...]
    missing: tuple[ReviewKind, ...]

    @property
    def failures(self) -> tuple[ReviewResult, ...]:
        return tuple(r for r in self.results if not r.passed)

    @property
    def all_passed(self) -> bool:
        return not self.failures and all(r.executed for r in self.results)

    def merged_with(self, rerun: ReviewReport) -> ReviewReport:
        """Fold re-run results over the previous ones, kind by kind."""
        updated = {r.kind: r for r in self.results}
        updated.update({r.kind: r for r in rerun.results})
        return ReviewReport(
            results=tuple(updated[k] for k in sorted(updated, key=lambda k: k.value)),
            missing=self.missing,
        )

    def as_dict(self) -> dict[str, Any]:
        return {"results": [r.as_dict() for r in self.results],
                "missing": [k.value for k in self.missing]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewReport:
        return cls(
            results=tuple(ReviewResult.from_dict(r) for r in data.get("results", [])),
            missing=tuple(ReviewKind(str(k)) for k in data.get("missing", [])),
        )


class ReviewBoard:
    """Runs the registered reviews; reports what it could not run."""

    def __init__(self, runners: tuple[ReviewRunner, ...]) -> None:
        kinds = [runner.kind for runner in runners]
        duplicate = sorted({k.value for k in kinds if kinds.count(k) > 1})
        if duplicate:
            raise ValueError(f"multiple runners registered for kind(s): {duplicate}")
        self._runners: dict[ReviewKind, ReviewRunner] = {
            runner.kind: runner for runner in runners
        }

    def registered_kinds(self) -> tuple[ReviewKind, ...]:
        return tuple(sorted(self._runners, key=lambda k: k.value))

    async def run_all(self, workspace: ProjectWorkspace) -> ReviewReport:
        return await self.run_kinds(workspace, self.registered_kinds())

    async def run_kinds(
        self, workspace: ProjectWorkspace, kinds: tuple[ReviewKind, ...]
    ) -> ReviewReport:
        results: list[ReviewResult] = []
        for kind in kinds:
            runner = self._runners.get(kind)
            if runner is None:
                continue
            started = time.monotonic()
            try:
                result = await runner.run(workspace)
            except Exception as exc:  # a crashed review is a failed review
                result = ReviewResult(
                    kind=kind, passed=False, executed=False,
                    summary=f"review crashed: {exc}",
                    duration_seconds=time.monotonic() - started,
                )
            results.append(result)
            workspace.record(f"review.{kind.value}", {
                "passed": result.passed, "executed": result.executed,
                "summary": result.summary,
            })
        missing = tuple(
            k for k in ReviewKind if k not in self._runners
        )
        return ReviewReport(results=tuple(results), missing=missing)


# ---------------------------------------------------------------------------
# Runners
# ---------------------------------------------------------------------------

class CommandReviewRunner:
    """A real command in the workspace; the exit code is the verdict."""

    def __init__(self, kind: ReviewKind, argv: tuple[str, ...],
                 *, timeout_seconds: float = 120.0) -> None:
        if not argv:
            raise ValueError("a command review needs a command")
        self.kind = kind
        self._argv = argv
        self._timeout = timeout_seconds

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult:
        started = time.monotonic()
        command = " ".join(self._argv)
        try:
            process = await asyncio.create_subprocess_exec(
                *self._argv, cwd=workspace.src,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return ReviewResult(
                kind=self.kind, passed=False, executed=False,
                summary=f"command could not start: {exc}",
                evidence=command,
                duration_seconds=time.monotonic() - started,
            )
        try:
            async with asyncio.timeout(self._timeout):
                stdout, _ = await process.communicate()
        except TimeoutError:
            process.kill()
            await process.wait()
            return ReviewResult(
                kind=self.kind, passed=False,
                summary=f"command timed out after {self._timeout}s",
                evidence=command,
                duration_seconds=time.monotonic() - started,
            )
        output = stdout.decode(errors="replace")
        passed = process.returncode == 0
        return ReviewResult(
            kind=self.kind, passed=passed,
            summary=(f"`{command}` exited {process.returncode}"),
            details=output[-4000:],
            evidence=command,
            duration_seconds=time.monotonic() - started,
        )


class PythonSyntaxLintRunner:
    """Hermetic lint floor: every ``.py`` file in ``src/`` must compile.

    This is a syntax/structure check, honestly labelled as such — attach a
    :class:`CommandReviewRunner` with a real linter for style enforcement.
    """

    kind = ReviewKind.LINT

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult:
        started = time.monotonic()
        files = [p for p in workspace.source_files() if p.suffix == ".py"]
        if not files:
            return ReviewResult(
                kind=self.kind, passed=False, executed=False,
                summary="no Python sources found to lint",
                duration_seconds=time.monotonic() - started,
            )
        problems: list[str] = []
        for path in files:
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except SyntaxError as exc:
                problems.append(f"{path.relative_to(workspace.src)}: {exc.msg} "
                                f"(line {exc.lineno})")
        return ReviewResult(
            kind=self.kind, passed=not problems,
            summary=(f"{len(files)} file(s) compiled cleanly" if not problems
                     else f"{len(problems)} file(s) with syntax errors"),
            details="\n".join(problems),
            evidence=f"compile() over {len(files)} file(s) under src/",
            duration_seconds=time.monotonic() - started,
        )


# Each pattern names exactly what it detects; a match is reported under
# that name so findings are inspectable, never vague.
_SECURITY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hardcoded secret assignment",
     re.compile(r"""(?i)\b(password|secret|api_key|token)\s*=\s*["'][^"']{4,}["']""")),
    ("eval() on dynamic input", re.compile(r"\beval\s*\(")),
    ("exec() on dynamic input", re.compile(r"\bexec\s*\(")),
    ("subprocess with shell=True", re.compile(r"shell\s*=\s*True")),
    ("pickle deserialization", re.compile(r"\bpickle\.loads?\s*\(")),
    ("yaml unsafe load", re.compile(r"\byaml\.load\s*\(")),
)


class StaticSecurityScanRunner:
    """Hermetic security floor: a named-pattern scan over the source tree.

    Not a substitute for a real SAST tool (attach one via
    :class:`CommandReviewRunner`); every finding names its pattern, file,
    and line so the fix loop gets actionable evidence.
    """

    kind = ReviewKind.SECURITY

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult:
        started = time.monotonic()
        files = [
            p for p in workspace.source_files()
            if p.suffix in (".py", ".js", ".ts", ".sh", ".yaml", ".yml")
        ]
        if not files:
            return ReviewResult(
                kind=self.kind, passed=False, executed=False,
                summary="no scannable sources found",
                duration_seconds=time.monotonic() - started,
            )
        findings: list[str] = []
        for path in files:
            for number, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
            ):
                findings.extend(
                    f"{path.relative_to(workspace.src)}:{number}: {name}"
                    for name, pattern in _SECURITY_PATTERNS
                    if pattern.search(line)
                )
        return ReviewResult(
            kind=self.kind, passed=not findings,
            summary=(f"{len(files)} file(s) scanned, no findings" if not findings
                     else f"{len(findings)} security finding(s)"),
            details="\n".join(findings),
            evidence=(f"pattern scan ({len(_SECURITY_PATTERNS)} named patterns) "
                      f"over {len(files)} file(s)"),
            duration_seconds=time.monotonic() - started,
        )


class DocumentationPresenceRunner:
    """Documentation floor: the required documents exist and are non-trivial."""

    kind = ReviewKind.DOCUMENTATION

    def __init__(self, required: tuple[str, ...] = ("README.md",),
                 minimum_chars: int = 200) -> None:
        self._required = required
        self._minimum_chars = minimum_chars

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult:
        started = time.monotonic()
        problems: list[str] = []
        for name in self._required:
            candidates = (workspace.src / name, workspace.root / name)
            existing: Path | None = next(
                (p for p in candidates if p.exists()), None
            )
            if existing is None:
                problems.append(f"{name} is missing")
            elif len(existing.read_text(encoding="utf-8").strip()) < self._minimum_chars:
                problems.append(
                    f"{name} is shorter than {self._minimum_chars} characters"
                )
        return ReviewResult(
            kind=self.kind, passed=not problems,
            summary=("all required documents present" if not problems
                     else f"{len(problems)} documentation problem(s)"),
            details="\n".join(problems),
            evidence=f"presence + length check over {', '.join(self._required)}",
            duration_seconds=time.monotonic() - started,
        )
