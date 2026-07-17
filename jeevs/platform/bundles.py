"""Capability bundles — the fifteen plugin implementations, locally real.

Phase 3B specialists consume :data:`CAPABILITY_INTERFACES`; Phase 3C's
plugin runtime hosts implementations of them. This module supplies the
default local implementations, each composed from the real Phase 3C
providers (terminal, filesystem, git, python toolchain, docker CLI,
artifact store) by constructor injection.

Honesty rules, enforced per call:

- A bundle method is *real* where the local environment can execute it
  (pytest runs, git commits, links resolve, secrets scan). Where the
  backing tool or configuration is absent (no ``flutter`` binary, no
  Postgres DSN, no model provider), the call returns a **failed ToolRun
  that names the missing dependency** — the specialist fails honestly
  instead of passing on fabricated evidence.
- Evidence kinds follow :data:`METHOD_EVIDENCE` — one table, shared with
  the test fakes' expectations, so a claim's declared evidence kind always
  matches what the bundle actually emits.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx
import yaml

from jeevs.agents import CognitionError, CognitionProvider, CognitionRequest, ToolRun
from jeevs.plugins import (
    DockerCli,
    LocalGit,
    LocalTerminal,
    PythonToolchain,
    WorkspaceFilesystem,
)
from jeevs.verification import EvidenceKind

METHOD_EVIDENCE: dict[str, EvidenceKind] = {
    "run_tests": EvidenceKind.TEST_REPORT,
    "test": EvidenceKind.TEST_REPORT,
    "run_eval": EvidenceKind.TEST_REPORT,
    "measure_retrieval": EvidenceKind.TEST_REPORT,
    "probe": EvidenceKind.HTTP,
    "verify_artifact": EvidenceKind.HTTP,
    "gradle": EvidenceKind.BUILD,
    "verify_signing": EvidenceKind.BUILD,
    "build": EvidenceKind.COMMAND,
    "build_image": EvidenceKind.BUILD,
    "run_container": EvidenceKind.BUILD,
}


def _kind(method: str) -> EvidenceKind:
    return METHOD_EVIDENCE.get(method, EvidenceKind.COMMAND)


def _from_provider(method: str, result: Any, command: str = "") -> ToolRun:
    """ProviderResult → ToolRun, preserving the load-bearing summary."""
    return ToolRun(
        ok=result.ok,
        command=command or result.action,
        summary=result.summary,
        evidence_kind=_kind(method),
        output=result.output,
        data=dict(result.data),
    )


def _missing(method: str, command: str, dependency: str) -> ToolRun:
    return ToolRun(
        ok=False, command=command,
        summary=f"unavailable: {dependency}",
        evidence_kind=_kind(method),
    )


def _which(binary: str) -> bool:
    return shutil.which(binary) is not None


class GitBundle:
    """git-tools: staged file changes, commits, diff stats — all real."""

    def __init__(self, fs: WorkspaceFilesystem, git: LocalGit) -> None:
        self._fs = fs
        self._git = git

    async def stage_files(self, files: Mapping[str, str]) -> ToolRun:
        written: list[str] = []
        for path, content in files.items():
            result = await self._fs.write(path, content)
            if not result.ok:
                return _from_provider("stage_files", result)
            written.append(path)
        result = await self._git.stage(tuple(written))
        run = _from_provider("stage_files", result)
        return ToolRun(ok=run.ok, command=run.command,
                       summary=f"{len(written)} file(s) written and staged",
                       evidence_kind=run.evidence_kind, output=run.output,
                       data={"files": written})

    async def commit(self, message: str) -> ToolRun:
        return _from_provider("commit", await self._git.commit(message))

    async def diff_stat(self) -> ToolRun:
        return _from_provider("diff_stat", await self._git.diff_stat())


class PythonBundle:
    """python-tools: pytest, ruff, mypy through the real toolchain."""

    def __init__(self, toolchain: PythonToolchain) -> None:
        self._toolchain = toolchain

    async def run_tests(self, target: str) -> ToolRun:
        return _from_provider("run_tests", await self._toolchain.pytest(target))

    async def lint(self, target: str) -> ToolRun:
        return _from_provider("lint", await self._toolchain.ruff(target))

    async def typecheck(self, target: str) -> ToolRun:
        return _from_provider("typecheck", await self._toolchain.mypy(target))


class FastapiBundle:
    """fastapi-tools: OpenAPI document validation (local, structural) and

    HTTP probes against the configured service URL."""

    def __init__(self, *, service_base_url: str = "",
                 client: httpx.AsyncClient | None = None) -> None:
        self._base_url = service_base_url.rstrip("/")
        self._client = client

    async def validate_openapi(self, document: str) -> ToolRun:
        command = "openapi.validate"
        try:
            parsed = yaml.safe_load(document)
        except yaml.YAMLError as exc:
            return ToolRun(ok=False, command=command,
                           summary=f"unparseable document: {exc}",
                           evidence_kind=_kind("validate_openapi"))
        problems = []
        if not isinstance(parsed, dict):
            problems.append("document is not a mapping")
        else:
            if "openapi" not in parsed:
                problems.append("missing 'openapi' version field")
            if not parsed.get("paths"):
                problems.append("missing or empty 'paths'")
            if "info" not in parsed:
                problems.append("missing 'info'")
        ok = not problems
        return ToolRun(
            ok=ok, command=command,
            summary="valid OpenAPI structure" if ok else "; ".join(problems),
            evidence_kind=_kind("validate_openapi"),
            data={"paths": sorted(parsed.get("paths", {})) if isinstance(parsed, dict) else []},
        )

    async def probe(self, method: str, path: str, expected_status: int) -> ToolRun:
        command = f"probe {method} {path}"
        if not self._base_url:
            return _missing("probe", command,
                            "no service_base_url configured for HTTP probes")
        client = self._client or httpx.AsyncClient(timeout=10.0)
        url = f"{self._base_url}/{path.lstrip('/')}"
        try:
            response = await client.request(method, url)
        except httpx.TransportError as exc:
            return ToolRun(ok=False, command=command,
                           summary=f"transport failure: {exc}",
                           evidence_kind=_kind("probe"))
        ok = response.status_code == expected_status
        return ToolRun(
            ok=ok, command=command,
            summary=f"{method} {url} -> {response.status_code} "
                    f"(expected {expected_status})",
            evidence_kind=_kind("probe"),
            output=response.text[:2000],
            data={"status": response.status_code},
        )


class PostgresBundle:
    """postgres-tools: psql and alembic against the configured DSN."""

    def __init__(self, terminal: LocalTerminal, *, dsn: str = "") -> None:
        self._terminal = terminal
        self._dsn = dsn

    async def _psql(self, method: str, sql: str) -> ToolRun:
        command = f"psql -c {sql[:80]!r}"
        if not self._dsn:
            return _missing(method, command, "no PostgreSQL DSN configured")
        if not _which("psql"):
            return _missing(method, command, "psql is not installed")
        result = await self._terminal.run(("psql", self._dsn, "-X", "-c", sql))
        return _from_provider(method, result, command)

    async def execute(self, sql: str) -> ToolRun:
        return await self._psql("execute", sql)

    async def explain(self, query: str) -> ToolRun:
        return await self._psql("explain", f"EXPLAIN (ANALYZE false) {query}")

    async def run_alembic(self, command: str) -> ToolRun:
        result = await self._terminal.run(
            ("python", "-m", "alembic", *command.split()),
        )
        return _from_provider("run_alembic", result, f"alembic {command}")


class FlutterBundle:
    """flutter-tools: the flutter CLI where installed."""

    def __init__(self, terminal: LocalTerminal) -> None:
        self._terminal = terminal

    async def _flutter(self, method: str, *args: str) -> ToolRun:
        command = f"flutter {' '.join(args)}"
        if not _which("flutter"):
            return _missing(method, command, "flutter CLI is not installed")
        return _from_provider(
            method, await self._terminal.run(("flutter", *args)), command,
        )

    async def analyze(self) -> ToolRun:
        return await self._flutter("analyze", "analyze", "--no-pub")

    async def test(self) -> ToolRun:
        return await self._flutter("test", "test", "--no-pub")

    async def build(self, target: str) -> ToolRun:
        return await self._flutter("build", "build", target)


class AndroidBundle:
    """android-tools: gradle wrapper first, system gradle second."""

    def __init__(self, terminal: LocalTerminal, workspace: Path) -> None:
        self._terminal = terminal
        self._workspace = workspace

    async def gradle(self, task: str) -> ToolRun:
        wrapper = self._workspace / "gradlew"
        if wrapper.is_file():
            binary = str(wrapper)
        elif _which("gradle"):
            binary = "gradle"
        else:
            return _missing("gradle", f"gradle {task}",
                            "neither ./gradlew nor gradle is available")
        result = await self._terminal.run((binary, task, "--console=plain"))
        return _from_provider("gradle", result, f"gradle {task}")

    async def verify_signing(self, artifact: str) -> ToolRun:
        command = f"apksigner verify {artifact}"
        if not _which("apksigner"):
            return _missing("verify_signing", command,
                            "apksigner is not installed")
        result = await self._terminal.run(
            ("apksigner", "verify", "--verbose", artifact),
        )
        return _from_provider("verify_signing", result, command)


class WebBundle:
    """web-tools: the project's npm scripts; a11y scans need a configured

    command (no default scanner is assumed into existence)."""

    def __init__(self, terminal: LocalTerminal, *,
                 accessibility_command: tuple[str, ...] = ()) -> None:
        self._terminal = terminal
        self._a11y = accessibility_command

    async def _npm(self, method: str, *args: str) -> ToolRun:
        command = f"npm {' '.join(args)}"
        if not _which("npm"):
            return _missing(method, command, "npm is not installed")
        return _from_provider(
            method, await self._terminal.run(("npm", *args)), command,
        )

    async def build(self) -> ToolRun:
        return await self._npm("build", "run", "build")

    async def test(self) -> ToolRun:
        return await self._npm("test", "test", "--", "--watch=false")

    async def accessibility_scan(self, target: str) -> ToolRun:
        if not self._a11y:
            return _missing("accessibility_scan", f"a11y-scan {target}",
                            "no accessibility_command configured")
        result = await self._terminal.run((*self._a11y, target))
        return _from_provider("accessibility_scan", result)


class DockerBundle:
    """docker-tools: the real docker CLI provider."""

    def __init__(self, docker: DockerCli) -> None:
        self._docker = docker

    async def build_image(self, tag: str, context: str) -> ToolRun:
        return _from_provider("build_image", await self._docker.build(tag, context))

    async def run_container(self, image: str, command: str) -> ToolRun:
        result = await self._docker.run(image, tuple(command.split()))
        return _from_provider("run_container", result)


class CiBundle:
    """ci-tools: structural validation of pipeline configuration (local)."""

    async def validate_config(self, config: str) -> ToolRun:
        command = "ci.validate_config"
        try:
            parsed = yaml.safe_load(config)
        except yaml.YAMLError as exc:
            return ToolRun(ok=False, command=command,
                           summary=f"unparseable YAML: {exc}",
                           evidence_kind=_kind("validate_config"))
        problems = []
        if not isinstance(parsed, dict) or not parsed:
            problems.append("config is not a non-empty mapping")
        elif not ({"jobs", "steps", "stages"} & set(parsed)):
            problems.append("no jobs/steps/stages section found")
        ok = not problems
        return ToolRun(ok=ok, command=command,
                       summary="pipeline structure valid" if ok
                       else "; ".join(problems),
                       evidence_kind=_kind("validate_config"))


class ReleaseBundle:
    """release-tools: annotated git tags and artifact verification."""

    def __init__(self, terminal: LocalTerminal, workspace: Path) -> None:
        self._terminal = terminal
        self._workspace = workspace

    async def tag(self, version: str, message: str) -> ToolRun:
        result = await self._terminal.run(
            ("git", "tag", "-a", version, "-m", message),
        )
        return _from_provider("tag", result, f"git tag -a {version}")

    async def verify_artifact(self, reference: str) -> ToolRun:
        command = f"verify_artifact {reference}"
        path = (self._workspace / reference).resolve()
        try:
            path.relative_to(self._workspace.resolve())
        except ValueError:
            return ToolRun(ok=False, command=command,
                           summary="reference escapes the workspace",
                           evidence_kind=_kind("verify_artifact"))
        if not path.is_file():
            return ToolRun(ok=False, command=command,
                           summary=f"artifact {reference} does not exist",
                           evidence_kind=_kind("verify_artifact"))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return ToolRun(ok=True, command=command,
                       summary=f"{reference}: {path.stat().st_size} bytes, "
                               f"sha256={digest[:16]}…",
                       evidence_kind=_kind("verify_artifact"),
                       data={"sha256": digest, "bytes": path.stat().st_size})


class ObservabilityBundle:
    """observability-tools: exercise a command and capture its telemetry."""

    def __init__(self, terminal: LocalTerminal) -> None:
        self._terminal = terminal

    async def capture_telemetry(self, exercise_command: str) -> ToolRun:
        argv = tuple(exercise_command.split())
        if not argv:
            return _missing("capture_telemetry", "capture_telemetry",
                            "empty exercise command")
        result = await self._terminal.run(argv)
        return _from_provider("capture_telemetry", result,
                              f"telemetry: {exercise_command}")


_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bghp_[A-Za-z0-9]{36}\b")),
    ("bearer-literal", re.compile(r"Authorization:\s*Bearer\s+[A-Za-z0-9._\-]{20,}")),
    ("generic-assignment", re.compile(
        r"(?i)\b(api_key|secret|password|token)\s*=\s*['\"][^'\"\s]{16,}['\"]")),
)


class SecurityBundle:
    """security-tools: real secret scanning; dependency audit via pip-audit

    where installed."""

    def __init__(self, terminal: LocalTerminal, workspace: Path) -> None:
        self._terminal = terminal
        self._workspace = workspace

    async def audit_dependencies(self, target: str) -> ToolRun:
        command = f"pip-audit {target}"
        if not _which("pip-audit"):
            return _missing("audit_dependencies", command,
                            "pip-audit is not installed")
        result = await self._terminal.run(("pip-audit", "--strict", "-r", target)
                                          if target.endswith(".txt")
                                          else ("pip-audit", "--strict"))
        return _from_provider("audit_dependencies", result, command)

    async def scan_secrets(self, target: str) -> ToolRun:
        command = f"scan_secrets {target}"
        root = (self._workspace / target).resolve()
        try:
            root.relative_to(self._workspace.resolve())
        except ValueError:
            return ToolRun(ok=False, command=command,
                           summary="target escapes the workspace",
                           evidence_kind=_kind("scan_secrets"))
        findings: list[dict[str, Any]] = []
        files = [root] if root.is_file() else [
            p for p in sorted(root.rglob("*"))
            if p.is_file() and p.stat().st_size < 1_000_000
            and ".git" not in p.parts
        ] if root.is_dir() else []
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for name, pattern in _SECRET_PATTERNS:
                for match in pattern.finditer(text):
                    line = text.count("\n", 0, match.start()) + 1
                    findings.append({
                        "file": str(path.relative_to(self._workspace)),
                        "line": line, "pattern": name,
                    })
        ok = not findings
        return ToolRun(
            ok=ok, command=command,
            summary=(f"scanned {len(files)} file(s); "
                     + ("no secrets found" if ok
                        else f"{len(findings)} finding(s)")),
            evidence_kind=_kind("scan_secrets"),
            data={"findings": findings, "files_scanned": len(files)},
        )


class AiBundle:
    """ai-tools: model-backed evaluation where a cognition provider is

    composed; honest failure where none is."""

    def __init__(self, fs: WorkspaceFilesystem,
                 cognition: CognitionProvider | None = None) -> None:
        self._fs = fs
        self._cognition = cognition

    async def run_eval(self, eval_set: str, template: str) -> ToolRun:
        command = f"run_eval {eval_set}"
        if self._cognition is None:
            return _missing("run_eval", command, "no model provider composed")
        read = await self._fs.read(eval_set)
        if not read.ok:
            return ToolRun(ok=False, command=command,
                           summary=f"eval set unreadable: {read.summary}",
                           evidence_kind=_kind("run_eval"))
        cases = []
        for line_no, line in enumerate(read.output.splitlines(), 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                cases.append((case["input"], str(case["expected"])))
            except (json.JSONDecodeError, KeyError, TypeError):
                return ToolRun(
                    ok=False, command=command,
                    summary=f"line {line_no}: not a JSONL case with "
                            "'input' and 'expected'",
                    evidence_kind=_kind("run_eval"),
                )
        if not cases:
            return ToolRun(ok=False, command=command, summary="empty eval set",
                           evidence_kind=_kind("run_eval"))
        passed = 0
        results = []
        for case_input, expected in cases:
            try:
                response = await self._cognition.generate(CognitionRequest(
                    purpose="run-eval-case", method=template,
                    work_order=str(case_input), max_output_tokens=1_000,
                ))
            except CognitionError as exc:
                results.append({"input": case_input, "error": str(exc)})
                continue
            hit = expected.lower() in response.content.lower()
            passed += hit
            results.append({"input": case_input, "expected": expected,
                            "passed": hit})
        return ToolRun(
            ok=passed == len(cases), command=command,
            summary=f"{passed}/{len(cases)} cases passed",
            evidence_kind=_kind("run_eval"),
            data={"results": results, "pass_rate": passed / len(cases)},
        )

    async def measure_retrieval(self, labeled_set: str) -> ToolRun:
        return _missing(
            "measure_retrieval", f"measure_retrieval {labeled_set}",
            "no retrieval index composed (knowledge index integration is a "
            "deployment concern)",
        )


class LoadTestBundle:
    """load-test-tools: runs the configured load command; percentiles come

    from the tool's JSON output, never invented."""

    def __init__(self, terminal: LocalTerminal, *,
                 load_command: tuple[str, ...] = ()) -> None:
        self._terminal = terminal
        self._load_command = load_command

    async def run_load(self, profile: str) -> ToolRun:
        command = f"run_load {profile}"
        if not self._load_command:
            return _missing("run_load", command, "no load_command configured")
        result = await self._terminal.run((*self._load_command, profile))
        run = _from_provider("run_load", result, command)
        data = dict(run.data)
        if run.ok and result.output.strip().startswith("{"):
            try:
                parsed = json.loads(result.output)
                for key in ("p50", "p95", "p99"):
                    if key in parsed:
                        data[key] = parsed[key]
            except json.JSONDecodeError:
                pass
        return ToolRun(ok=run.ok, command=run.command, summary=run.summary,
                       evidence_kind=run.evidence_kind, output=run.output,
                       data=data)


_MD_LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)[^)]*\)")


class DocsBundle:
    """docs-tools: relative-link checking and doctest execution — both real."""

    def __init__(self, terminal: LocalTerminal, workspace: Path) -> None:
        self._terminal = terminal
        self._workspace = workspace

    async def check_links(self, target: str) -> ToolRun:
        command = f"check_links {target}"
        root = (self._workspace / target).resolve()
        try:
            root.relative_to(self._workspace.resolve())
        except ValueError:
            return ToolRun(ok=False, command=command,
                           summary="target escapes the workspace",
                           evidence_kind=_kind("check_links"))
        files = [root] if root.is_file() else sorted(root.rglob("*.md"))
        broken: list[dict[str, str]] = []
        checked = 0
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for match in _MD_LINK.finditer(text):
                reference = match.group(1)
                if "://" in reference or reference.startswith("mailto:"):
                    continue  # external links need a network policy, not a guess
                checked += 1
                if not (path.parent / reference).resolve().exists():
                    broken.append({"file": str(path.relative_to(self._workspace)),
                                   "link": reference})
        ok = not broken
        return ToolRun(
            ok=ok, command=command,
            summary=f"{checked} relative link(s) checked; "
                    + ("all resolve" if ok else f"{len(broken)} broken"),
            evidence_kind=_kind("check_links"),
            data={"broken": broken, "checked": checked},
        )

    async def run_examples(self, target: str) -> ToolRun:
        result = await self._terminal.run(
            ("python", "-m", "doctest", target, "-v"),
        )
        return _from_provider("run_examples", result, f"doctest {target}")
