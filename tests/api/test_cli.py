"""The CLI over a fake-bundle platform — every command, green paths."""

import pytest

import jeevs.cli as cli
from jeevs.platform import JeevsPlatform
from tests.agents.conftest import FakeCognition
from tests.api.conftest import fake_bundles
from tests.conftest import make_config


@pytest.fixture(autouse=True)
def local_platform(tmp_path, monkeypatch):
    """Point the CLI's composition root at a fake-bundle platform."""
    log: list[tuple[str, str]] = []

    def build(state_dir, backend="sqlite"):
        return JeevsPlatform(
            config=make_config(), state_dir=state_dir, backend=backend,
            cognition=FakeCognition(), bundles=fake_bundles(log),
        )

    monkeypatch.setattr(cli, "build_platform", build)
    return build


def run(args, tmp_path):
    return cli.main(["--state-dir", str(tmp_path / "state"), *args])


def test_init(tmp_path, capsys):
    assert run(["init"], tmp_path) == 0
    out = capsys.readouterr().out
    assert "15 hosted" in out
    assert "complete" in out


def test_create_project(tmp_path, capsys):
    assert run(["create", "Invoice API", "--repository", "o/r"], tmp_path) == 0
    assert "invoice-api" in capsys.readouterr().out


def test_plan_previews_without_executing(tmp_path, capsys):
    code = run([
        "plan", "design the API",
        "--step", "api-contract-architect:design the contract",
    ], tmp_path)
    assert code == 0
    out = capsys.readouterr().out
    assert "Planned steps" in out
    assert "task_class=" in out
    assert "gate=" in out


def test_execute_completes(tmp_path, capsys):
    code = run([
        "execute", "design and implement the invoices API",
        "--criterion", "route conforms: GET /api/v1/resource -> 200",
        "--step", "api-contract-architect:design the invoices api contract",
        "--step", "specialist=fastapi-runtime-specialist,id=implement,"
                  "desc=implement the routes,deps=step-1",
    ], tmp_path)
    assert code == 0
    out = capsys.readouterr().out
    assert "Outcome: completed" in out
    assert "Spend:" in out


def test_dashboard(tmp_path, capsys):
    assert run(["dashboard"], tmp_path) == 0
    assert "Engineering Intelligence Dashboard" in capsys.readouterr().out


def test_plugin_list(tmp_path, capsys):
    assert run(["plugin", "list"], tmp_path) == 0
    out = capsys.readouterr().out
    assert "git-tools" in out and "python-tools" in out


def test_skill_list(tmp_path, capsys):
    assert run(["skill", "list"], tmp_path) == 0
    assert "api-contract-design" in capsys.readouterr().out


def test_status_and_improve_and_update(tmp_path, capsys):
    assert run(["status"], tmp_path) == 0
    assert run(["improve"], tmp_path) == 0
    assert "advisory" in capsys.readouterr().out.lower()
    assert run(["update"], tmp_path) == 0
    assert "never updates" in capsys.readouterr().out.lower()


def test_workflow_list(tmp_path, capsys):
    assert run(["workflow", "list"], tmp_path) == 0
    assert "recoverable runs" in capsys.readouterr().out
