"""Engineering reports: content fidelity and markdown rendering."""

from jeevs.prime import DirectiveOutcome, Prime, render_markdown

from tests.conftest import ScriptedExecutor, item, objective


async def test_report_and_markdown_for_a_completed_directive(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    report = await prime.handle(objective(
        item("build"),
        item("final", depends_on=("build",), gate="code-change"),
    ))
    assert report.outcome is DirectiveOutcome.COMPLETED
    assert report.intent_kind == "build"
    assert report.complexity == "standard"
    assert {s.step_id for s in report.steps} == {"build", "final"}
    final = next(s for s in report.steps if s.step_id == "final")
    assert final.gate == "code-change"
    assert final.gate_passed is True
    assert final.specialist == "builder"
    assert final.tokens_spent == 150

    rendered = render_markdown(report)
    assert "# Engineering Report — completed" in rendered
    assert "## Success criteria" in rendered
    assert "| claim final | yes |" in rendered
    assert "## Execution" in rendered
    assert "code-change (passed)" in rendered
    assert "## Spend" in rendered
    assert "claude-sonnet-5: 300 tokens" in rendered


async def test_failure_report_carries_the_reason(
    prime: Prime, executor: ScriptedExecutor
) -> None:
    executor.fail_times["doomed"] = 99
    report = await prime.handle(objective(item("doomed"), criteria=("claim doomed",)))
    rendered = render_markdown(report)
    assert "# Engineering Report — failed" in rendered
    assert "## Failure" in rendered
    assert "doomed" in rendered
    assert "### Step failures" in rendered


async def test_clarification_report_lists_the_questions(prime: Prime) -> None:
    from jeevs.prime import Objective

    report = await prime.handle(Objective(statement="improve things"))
    rendered = render_markdown(report)
    assert "# Engineering Report — needs clarification" in rendered
    assert "## Clarifications needed" in rendered
    assert "success criteria" in rendered.lower()
