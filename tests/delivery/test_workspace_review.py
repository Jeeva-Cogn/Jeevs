"""Workspace invariants and the self-review board's honesty rules."""

import sys
from pathlib import Path

import pytest

from jeevs.delivery import (
    CommandReviewRunner,
    DocumentationPresenceRunner,
    ProjectWorkspace,
    PythonSyntaxLintRunner,
    ReviewBoard,
    ReviewKind,
    ReviewReport,
    StaticSecurityScanRunner,
    WorkspaceError,
)


@pytest.fixture
def workspace(tmp_path: Path) -> ProjectWorkspace:
    return ProjectWorkspace(tmp_path, "todo-app")


def test_workspace_layout_and_confinement(workspace: ProjectWorkspace) -> None:
    assert workspace.src.is_dir()
    assert workspace.checkpoints_dir.is_dir()
    workspace.write_source("pkg/mod.py", "x = 1\n")
    assert (workspace.src / "pkg/mod.py").read_text() == "x = 1\n"
    with pytest.raises(WorkspaceError):
        workspace.write_source("../escape.py", "x")
    with pytest.raises(WorkspaceError):
        workspace.write_artifact("../../escape.md", "x")
    with pytest.raises(WorkspaceError):
        ProjectWorkspace(workspace.root.parent, "../evil")


def test_timeline_is_append_only_and_sequenced(workspace: ProjectWorkspace) -> None:
    workspace.record("delivery.received", {"statement": "build it"})
    workspace.record("delivery.prd")
    events = workspace.timeline()
    assert [e["sequence"] for e in events] == [1, 2]
    assert events[0]["payload"] == {"statement": "build it"}


def test_checkpoints_are_numbered_and_resumable(workspace: ProjectWorkspace) -> None:
    workspace.save_checkpoint("requirements", {"prd": {"a": 1}})
    workspace.save_checkpoint("architecture", {"design": {"b": 2}})
    names = [p.name for p in workspace.list_checkpoints()]
    assert names == ["001-requirements.json", "002-architecture.json"]
    latest = workspace.latest_checkpoint()
    assert latest is not None
    assert latest["checkpoint"] == "architecture"
    assert latest["state"] == {"design": {"b": 2}}


async def test_git_commit_is_honest(workspace: ProjectWorkspace) -> None:
    workspace.write_source("mod.py", "x = 1\n")
    commit = await workspace.commit("implementation")
    log = (workspace.logs_dir / "delivery.log").read_text()
    if commit is None:
        # No git available: the skip is recorded, never faked.
        assert "git commit skipped" in log
    else:
        assert len(commit) == 40
        assert commit[:12] in log


async def test_lint_runner_passes_and_fails(workspace: ProjectWorkspace) -> None:
    runner = PythonSyntaxLintRunner()
    empty = await runner.run(workspace)
    assert not empty.passed and not empty.executed  # nothing to lint ≠ pass

    workspace.write_source("good.py", "x = 1\n")
    ok = await runner.run(workspace)
    assert ok.passed and ok.executed

    workspace.write_source("bad.py", "def broken(:\n")
    bad = await runner.run(workspace)
    assert not bad.passed
    assert "bad.py" in bad.details


async def test_security_scan_names_its_findings(workspace: ProjectWorkspace) -> None:
    workspace.write_source("app.py", 'password = "hunter22-hunter22"\n')
    result = await StaticSecurityScanRunner().run(workspace)
    assert not result.passed
    assert "app.py:1: hardcoded secret assignment" in result.details

    workspace.write_source("app.py", "x = 1\n")
    assert (await StaticSecurityScanRunner().run(workspace)).passed


async def test_documentation_runner(workspace: ProjectWorkspace) -> None:
    result = await DocumentationPresenceRunner().run(workspace)
    assert not result.passed
    assert "README.md is missing" in result.details

    workspace.write_source("README.md", "# App\n" + "content " * 40)
    assert (await DocumentationPresenceRunner().run(workspace)).passed


async def test_command_runner_uses_real_exit_codes(
    workspace: ProjectWorkspace,
) -> None:
    ok = await CommandReviewRunner(
        ReviewKind.TESTS, (sys.executable, "-c", "print('ok')")
    ).run(workspace)
    assert ok.passed and ok.executed
    assert "ok" in ok.details

    bad = await CommandReviewRunner(
        ReviewKind.TESTS, (sys.executable, "-c", "raise SystemExit(3)")
    ).run(workspace)
    assert not bad.passed
    assert "exited 3" in bad.summary

    missing = await CommandReviewRunner(
        ReviewKind.TESTS, ("definitely-not-a-command-anywhere",)
    ).run(workspace)
    assert not missing.passed and not missing.executed


async def test_board_reports_missing_kinds_and_merges(
    workspace: ProjectWorkspace,
) -> None:
    workspace.write_source("good.py", "x = 1\n")
    board = ReviewBoard((PythonSyntaxLintRunner(), StaticSecurityScanRunner()))
    report = await board.run_all(workspace)
    assert {r.kind for r in report.results} == {ReviewKind.LINT, ReviewKind.SECURITY}
    assert ReviewKind.TESTS in report.missing
    assert report.all_passed  # missing kinds are disclosed, not failed

    # Merge: a re-run result replaces its kind, others survive.
    workspace.write_source("bad.py", "def broken(:\n")
    rerun = await board.run_kinds(workspace, (ReviewKind.LINT,))
    merged = report.merged_with(rerun)
    assert not merged.all_passed
    assert {r.kind for r in merged.results} == {ReviewKind.LINT, ReviewKind.SECURITY}
    # Serialization round-trip for checkpoints.
    assert ReviewReport.from_dict(merged.as_dict()) == merged


def test_duplicate_runners_rejected() -> None:
    with pytest.raises(ValueError):
        ReviewBoard((PythonSyntaxLintRunner(), PythonSyntaxLintRunner()))
