"""Real local providers, exercised for real: jailed filesystem, governed

terminal, git over subprocess, artifact store."""

from pathlib import Path

from jeevs.plugins import (
    LocalArtifactStore,
    LocalGit,
    LocalTerminal,
    WorkspaceFilesystem,
)


async def test_filesystem_is_jailed(tmp_path: Path) -> None:
    fs = WorkspaceFilesystem(tmp_path)
    ok = await fs.write("src/module.py", "x = 1\n")
    assert ok.ok
    read = await fs.read("src/module.py")
    assert read.ok and read.output == "x = 1\n"
    listing = await fs.listdir("src")
    assert listing.data["entries"] == ["module.py"]

    escape = await fs.read("../../etc/passwd")
    assert not escape.ok and "escapes the workspace" in escape.summary
    escape_write = await fs.write("/etc/evil", "no")
    assert not escape_write.ok


async def test_terminal_runs_argument_vectors_with_timeouts(tmp_path: Path) -> None:
    terminal = LocalTerminal(tmp_path)
    ok = await terminal.run(("python3", "-c", "print('governed')"))
    assert ok.ok and "governed" in ok.output and ok.data["returncode"] == 0

    fail = await terminal.run(("python3", "-c", "raise SystemExit(3)"))
    assert not fail.ok and fail.data["returncode"] == 3

    missing = await terminal.run(("no-such-binary-xyz",))
    assert not missing.ok and "could not start" in missing.summary

    slow = await terminal.run(
        ("python3", "-c", "import time; time.sleep(5)"), timeout_seconds=0.3,
    )
    assert not slow.ok and slow.summary == "timed out"


async def test_git_provider_end_to_end(tmp_path: Path) -> None:
    terminal = LocalTerminal(tmp_path)
    for argv in (("git", "init", "-q"),
                 ("git", "config", "user.email", "test@jeevs.local"),
                 ("git", "config", "user.name", "Jeevs Test")):
        assert (await terminal.run(argv)).ok
    git = LocalGit(terminal)
    (tmp_path / "a.txt").write_text("content\n")
    assert (await git.stage(("a.txt",))).ok
    commit = await git.commit("test: real commit through the provider")
    assert commit.ok
    status = await git.status()
    assert status.ok and status.output.strip() == ""


async def test_artifact_store_round_trip(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "artifacts")
    put = await store.put("reports/run-1.md", "# report\n")
    assert put.ok
    got = await store.get("reports/run-1.md")
    assert got.ok and got.output == "# report\n"
    listing = await store.list_artifacts("reports")
    assert listing.data["entries"] == ["run-1.md"]
