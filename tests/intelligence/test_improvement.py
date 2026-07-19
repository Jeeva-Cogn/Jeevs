"""The controlled improvement framework: approval-gated, never automatic."""

import pytest

from jeevs.intelligence import (
    ImprovementPipeline,
    ImprovementState,
    ImprovementStateError,
    Lesson,
    SelfApprovalError,
    next_version,
)


def lesson() -> Lesson:
    return Lesson(
        statement="keyset pagination guidance needs the composite-cursor case",
        evidence="directive d-42: query-optimization step retried twice on "
                 "deep-page latency; capacity report attached",
        affected=("query-optimization",),
    )


def test_full_lifecycle_to_proposals() -> None:
    pipeline = ImprovementPipeline()
    case = pipeline.open_case("invoice-api", ("d-42",), (lesson(),))
    assert case.state is ImprovementState.DRAFT

    pipeline.submit_for_review(case.case_id)
    pipeline.decide(case.case_id, approved=True, reviewer="operator",
                    notes="agreed; the skill's Patterns section gains the case")
    proposals = pipeline.generate_proposals(
        case.case_id, {"query-optimization": "1.0.0"}, significant=True,
    )
    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.current_version == "1.0.0"
    assert proposal.proposed_version == "1.1.0"      # version increment
    assert "evidence:" in proposal.rationale
    assert pipeline.cases()[0].state is ImprovementState.PROPOSED


def test_nothing_updates_automatically() -> None:
    """The terminal artifact is a proposal object; the pipeline exposes no

    filesystem writes at all — updating skills/knowledge is human work."""
    import jeevs.intelligence.improvement as module

    with open(module.__file__, encoding="utf-8") as handle:
        source = handle.read()
    assert "write_text" not in source and "open(" not in source


def test_self_approval_is_rejected() -> None:
    pipeline = ImprovementPipeline()
    case = pipeline.open_case("p", ("d-1",), (lesson(),))
    pipeline.submit_for_review(case.case_id)
    with pytest.raises(SelfApprovalError):
        pipeline.decide(case.case_id, approved=True, reviewer="prime")
    with pytest.raises(SelfApprovalError):
        pipeline.decide(case.case_id, approved=True, reviewer="intelligence-engine")


def test_lifecycle_is_enforced() -> None:
    pipeline = ImprovementPipeline()
    case = pipeline.open_case("p", ("d-1",), (lesson(),))
    with pytest.raises(ImprovementStateError, match="expected under_review"):
        pipeline.decide(case.case_id, approved=True, reviewer="operator")
    pipeline.submit_for_review(case.case_id)
    pipeline.decide(case.case_id, approved=False, reviewer="operator", notes="no")
    with pytest.raises(ImprovementStateError, match="expected approved"):
        pipeline.generate_proposals(case.case_id, {"query-optimization": "1.0.0"})


def test_lessons_require_evidence() -> None:
    pipeline = ImprovementPipeline()
    with pytest.raises(ImprovementStateError, match="without evidence"):
        pipeline.open_case("p", ("d-1",), (
            Lesson("we should be better", "", ("query-optimization",)),
        ))


def test_version_arithmetic() -> None:
    assert next_version("1.0.0", significant=True) == "1.1.0"
    assert next_version("1.4.2", significant=False) == "1.4.3"
