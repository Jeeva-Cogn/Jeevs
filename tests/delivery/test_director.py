"""End-to-end delivery lifecycle through the real Prime pipeline.

"Prime, build a modern Todo application" — with stub specialists at the
executor seam and everything else real: the organization plan, governance,
budgets, verification, gates, the workspace, self-review, fix rounds,
checkpoints, resume, deliverables, and the sign-off."""

from pathlib import Path

from jeevs.delivery import DeliveryOutcome, ProductRequest, ProgressReporter
from tests.delivery.conftest import (
    CRITERIA,
    DeliveryStubExecutor,
    delivery_scripts,
    make_director,
    make_prime,
)


def todo_request() -> ProductRequest:
    return ProductRequest(
        statement="build a modern Todo application",
        project_name="todo-app",
        declared_requirements=(
            "users can create todo items",
            "users can list and complete todo items",
        ),
        declared_acceptance_criteria=CRITERIA,
        declared_technical_requirements=("persist items in a database",),
        constraints=("python only",),
    )


async def test_full_delivery_lifecycle(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(delivery_scripts())
    prime, services = await make_prime(executor)
    lines: list[str] = []
    director = make_director(
        prime, services, tmp_path, progress=ProgressReporter(lines.append)
    )

    report = await director.deliver(todo_request())

    assert report.outcome == DeliveryOutcome.COMPLETED, report.failure_reason
    assert report.phases_completed == (
        "requirements", "architecture", "planning", "implementation",
        "self_review", "packaging",
    )
    # The implementation went through Prime: every module step ran once.
    assert executor.calls["module-domain"] == 1
    assert executor.calls["assurance-review"] == 1

    # Live narration covered the lifecycle and the specialist lanes.
    assert "Planning..." in lines
    assert "Architecture..." in lines
    assert "Backend..." in lines
    assert "Frontend..." in lines
    assert "Database..." in lines
    assert "Security..." in lines
    assert "Completed." in lines

    # The workspace holds the real source tree the specialists produced.
    workspace = report.workspace_root
    assert (workspace / "src/todo_app/domain.py").exists()
    assert (workspace / "src/README.md").exists()
    assert (workspace / "artifacts/prd.json").exists()
    assert (workspace / "artifacts/design.json").exists()
    assert (workspace / "artifacts/reviews/assurance-security/threat-model.md").exists()

    # Deliverables exist and the sign-off is granted on enumerated checks.
    assert report.deliverables is not None
    for path in report.deliverables.paths():
        assert path.exists()
    assert report.sign_off is not None and report.sign_off.signed
    assert any("directive(s) completed" in c for c in report.sign_off.checks)

    # Reviews actually executed and passed.
    assert report.review is not None
    assert report.review.all_passed
    # Checkpoints recorded every phase for resume.
    names = [p.name for p in sorted((workspace / "checkpoints").iterdir())]
    assert names[0] == "001-requirements.json"
    assert names[-1] == "006-packaging.json"


async def test_underspecified_request_yields_questions(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(delivery_scripts())
    prime, services = await make_prime(executor)
    director = make_director(prime, services, tmp_path)

    report = await director.deliver(
        ProductRequest(statement="build a modern Todo application")
    )
    assert report.outcome == DeliveryOutcome.NEEDS_CLARIFICATION
    assert report.clarifications
    # Nothing was fabricated: no specialist ran, no source exists.
    assert executor.calls == {}
    assert not list((report.workspace_root / "src").iterdir())


async def test_fix_loop_repairs_a_failed_security_review(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(delivery_scripts(insecure_first=True))
    prime, services = await make_prime(executor)
    director = make_director(prime, services, tmp_path)

    report = await director.deliver(todo_request())

    assert report.outcome == DeliveryOutcome.COMPLETED, report.failure_reason
    # The fix round went through Prime as a directive of its own.
    assert executor.calls["fix-security"] == 1
    assert len(report.implementation) == 2
    assert report.implementation[1].statement.startswith("Fix round 1")
    # The fixed source is what remains on disk.
    domain = (report.workspace_root / "src/todo_app/domain.py").read_text()
    assert "password" not in domain
    assert report.review is not None and report.review.all_passed
    assert report.sign_off is not None and report.sign_off.signed


async def test_unfixable_reviews_fail_honestly(tmp_path: Path) -> None:
    scripts = delivery_scripts(insecure_first=True)
    # The "fix" never actually removes the finding.
    scripts["fix-security"] = dict(scripts["module-domain"])
    executor = DeliveryStubExecutor(scripts)
    prime, services = await make_prime(executor)
    director = make_director(prime, services, tmp_path, max_fix_rounds=2)

    report = await director.deliver(todo_request())

    assert report.outcome == DeliveryOutcome.FAILED
    assert "reviews still failing after 2 fix round(s)" in report.failure_reason
    assert "security" in report.failure_reason
    assert executor.calls["fix-security"] == 2
    assert report.sign_off is None  # no sign-off on a failed delivery


async def test_failed_implementation_reports_the_real_reason(
    tmp_path: Path,
) -> None:
    # module-api fails beyond the retry budget (max_step_retries=1).
    executor = DeliveryStubExecutor(
        delivery_scripts(), fail_times={"module-api": 5}
    )
    prime, services = await make_prime(executor)
    director = make_director(prime, services, tmp_path)

    report = await director.deliver(todo_request())

    assert report.outcome == DeliveryOutcome.FAILED
    assert "implementation directive failed" in report.failure_reason
    assert "module-api" in report.failure_reason
    assert report.sign_off is None


async def test_resume_continues_after_the_last_checkpoint(tmp_path: Path) -> None:
    # First attempt dies during implementation.
    failing = DeliveryStubExecutor(
        delivery_scripts(), fail_times={"module-api": 5}
    )
    prime, services = await make_prime(failing)
    director = make_director(prime, services, tmp_path)
    first = await director.deliver(todo_request())
    assert first.outcome == DeliveryOutcome.FAILED
    checkpointed = [p.name for p in sorted(
        (first.workspace_root / "checkpoints").iterdir()
    )]
    assert checkpointed == [
        "001-requirements.json", "002-architecture.json", "003-planning.json",
    ]

    # Resume with a healthy stack: requirements/architecture/planning are
    # reloaded from checkpoints; implementation re-runs from its start.
    healthy = DeliveryStubExecutor(delivery_scripts())
    prime2, services2 = await make_prime(healthy)
    director2 = make_director(prime2, services2, tmp_path)
    second = await director2.resume(todo_request())

    assert second.outcome == DeliveryOutcome.COMPLETED, second.failure_reason
    assert second.phases_completed == (
        "requirements", "architecture", "planning", "implementation",
        "self_review", "packaging",
    )
    assert healthy.calls["module-api"] == 1
    assert second.sign_off is not None and second.sign_off.signed
    # The resume itself is on the timeline.
    timeline = (second.workspace_root / "timeline.jsonl").read_text()
    assert "delivery.resumed" in timeline
