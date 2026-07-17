"""SqliteRunStore: protocol semantics, snapshot fidelity, crash recovery."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from jeevs.persistence import SerializationError, SqliteRunStore
from jeevs.persistence.serialization import decode_run, encode_run
from jeevs.routing import TaskClass
from jeevs.workflow import (
    RunStatus,
    StepSpec,
    StepStatus,
    UnknownRunError,
    WorkflowRun,
    WorkflowSpec,
)


def make_run() -> WorkflowRun:
    spec = WorkflowSpec(
        name="ship-endpoint",
        description="contract, implementation",
        steps=(
            StepSpec("design", "design the API contract",
                     TaskClass.DEEP_REASONING, gate="delivery"),
            StepSpec("implement", "implement the route",
                     TaskClass.CODE_GENERATION, depends_on=("design",),
                     token_budget=4000, max_retries=1),
        ),
    )
    spec.validate()
    run = WorkflowRun(spec=spec, correlation_id="corr-7")
    run.status = RunStatus.RUNNING
    run.started_at = datetime.now(UTC)
    design = run.steps["design"]
    design.status = StepStatus.SUCCEEDED
    design.attempts = 1
    design.output = {
        "assigned_model": "claude-opus-4-8",
        "claims": ["contract validates as OpenAPI"],
        "finished": datetime.now(UTC),
    }
    run.steps["implement"].status = StepStatus.READY
    return run


async def test_save_load_returns_live_object(tmp_path: Path) -> None:
    store = SqliteRunStore(tmp_path / "runs.db")
    run = make_run()
    await store.save(run)
    assert await store.load(run.run_id) is run     # identity, like the reference store


async def test_load_unknown_raises(tmp_path: Path) -> None:
    store = SqliteRunStore(tmp_path / "runs.db")
    with pytest.raises(UnknownRunError):
        await store.load("never-saved")


async def test_list_active_excludes_terminal(tmp_path: Path) -> None:
    store = SqliteRunStore(tmp_path / "runs.db")
    active = make_run()
    done = make_run()
    done.status = RunStatus.SUCCEEDED
    await store.save(active)
    await store.save(done)
    assert await store.list_active() == [active.run_id]


async def test_recovery_after_restart(tmp_path: Path) -> None:
    """The crash-recovery contract: a new store over the same file

    reconstructs the run from its last saved snapshot."""
    path = tmp_path / "runs.db"
    first = SqliteRunStore(path)
    run = make_run()
    await first.save(run)
    first.close()

    recovered_store = SqliteRunStore(path)
    recovered = await recovered_store.load(run.run_id)
    assert recovered is not run
    assert recovered.run_id == run.run_id
    assert recovered.status is RunStatus.RUNNING
    assert recovered.correlation_id == "corr-7"
    assert recovered.spec.steps[1].task_class is TaskClass.CODE_GENERATION
    assert recovered.spec.steps[1].depends_on == ("design",)
    design = recovered.steps["design"]
    assert design.status is StepStatus.SUCCEEDED
    assert design.attempts == 1
    assert design.output["claims"] == ["contract validates as OpenAPI"]
    assert design.output["finished"] == run.steps["design"].output["finished"]
    # The recovered run is orchestratable: dependencies resolve.
    assert [s.spec.step_id for s in recovered.runnable_steps()] == ["implement"]
    assert await recovered_store.list_active() == [run.run_id]


async def test_unserializable_output_fails_at_save(tmp_path: Path) -> None:
    """A run that cannot be recovered must fail when saved, not later."""
    store = SqliteRunStore(tmp_path / "runs.db")
    run = make_run()
    run.steps["design"].output["handle"] = object()
    with pytest.raises(SerializationError, match=r"\$\.steps\.design\.output\.handle"):
        await store.save(run)


def test_snapshot_roundtrip_is_exact() -> None:
    run = make_run()
    restored = decode_run(encode_run(run))
    assert encode_run(restored) == encode_run(run)
