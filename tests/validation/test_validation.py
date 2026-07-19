"""Real-world validation harness: honest records, trends, advisory reports.

The harness must record what actually happened — never fabricate a delivery or
a quality score — and the improvement reports must be advisory only (Jeevs is
never auto-modified). Keyless, Prime runs the pipeline but cannot generate; the
record must say so and leave quality metrics unscored.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jeevs.validation import (
    ALL_SPECS,
    LEVEL_1,
    LEVEL_2,
    LEVEL_3,
    BenchmarkHistory,
    generate_reports,
    run_delivery,
    spec_by_name,
    specs_for_level,
)
from jeevs.validation.harness import QUALITATIVE_METRICS


@pytest.fixture
async def platform():
    with tempfile.TemporaryDirectory() as tmp:
        from jeevs.platform import JeevsPlatform
        p = JeevsPlatform(state_dir=Path(tmp))
        await p.start()
        try:
            yield p
        finally:
            await p.stop()


# -- specs -------------------------------------------------------------------

def test_spec_catalog_covers_all_three_levels() -> None:
    assert len(LEVEL_1) == 6
    assert len(LEVEL_2) == 7
    assert len(LEVEL_3) == 6
    assert len(ALL_SPECS) == 19
    assert {s.level for s in ALL_SPECS} == {1, 2, 3}
    assert spec_by_name("todo-app").level == 1
    assert spec_by_name("nonexistent") is None
    assert len(specs_for_level(2)) == 7


# -- delivery record honesty -------------------------------------------------

async def test_delivery_records_real_outcome_and_no_fake_scores(platform) -> None:
    record = await run_delivery(platform, spec_by_name("todo-app"))
    assert record.spec == "todo-app"
    assert record.execution_seconds >= 0
    # Keyless: quality metrics are unscored (None), NOT fabricated.
    assert set(record.scored) == set(QUALITATIVE_METRICS)
    assert all(v is None for v in record.scored.values())
    assert record.requirement_coverage is None      # not measurable without a build
    assert "No model backend configured" in record.notes
    assert record.tokens == 0                         # no generation → no tokens


async def test_delivery_record_serializes(platform) -> None:
    import json
    record = await run_delivery(platform, spec_by_name("url-shortener"))
    doc = json.loads(json.dumps(record.as_dict()))
    assert doc["spec"] == "url-shortener"
    assert doc["level"] == 1


# -- benchmark history / trends ----------------------------------------------

async def test_history_tracks_trends_and_summary(platform) -> None:
    history = BenchmarkHistory()
    for spec in LEVEL_1[:3]:
        history.record(await run_delivery(platform, spec))

    assert len(history.records) == 3
    trend = history.trend("execution_seconds")
    assert len(trend) == 3
    assert all(v is not None for _, v in trend)
    summary = history.summary()
    assert summary["deliveries"] == 3
    assert "execution_seconds" in summary["averages"]


def test_compare_latest_needs_two_scored_deliveries() -> None:
    history = BenchmarkHistory()
    assert history.compare_latest("execution_seconds")["delta"] is None


def test_trend_rejects_unknown_metric() -> None:
    with pytest.raises(ValueError):
        BenchmarkHistory().trend("made_up_metric")


# -- improvement reports (advisory only) -------------------------------------

async def test_improvement_reports_are_advisory_and_grounded(platform) -> None:
    history = BenchmarkHistory()
    for spec in LEVEL_1[:2]:
        history.record(await run_delivery(platform, spec))

    reports = generate_reports(history.records)
    # Every recommendation is advisory — Jeevs is never auto-modified.
    for report in reports.values():
        assert report.auto_apply is False
        assert report.as_dict()["requires_operator_approval"] is True
    # Keyless, the engineering report recommends configuring a model backend.
    assert any("model backend" in r.lower()
               for r in reports["engineering"].recommendations)
    # The report set covers the required kinds.
    assert {"failure_analysis", "cost_analysis", "time_analysis",
            "architecture"} <= set(reports)


def test_reports_on_empty_history_do_not_crash() -> None:
    reports = generate_reports([])
    assert reports["failure_analysis"].recommendations
    assert all(not r.auto_apply for r in reports.values())
