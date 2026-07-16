"""Decision engine: classification, the tie-breaker ladder, approvals."""

import pytest

from jeevs.governance import RiskLevel
from jeevs.prime import (
    DecisionEngine,
    DecisionOption,
    DecisionSignals,
    DecisionType,
    LadderCriterion,
)


@pytest.fixture
def engine() -> DecisionEngine:
    return DecisionEngine(escalation_threshold=RiskLevel.HIGH)


def test_type1_signals(engine: DecisionEngine) -> None:
    assert engine.classify(DecisionSignals()) is DecisionType.REVERSIBLE
    assert engine.classify(DecisionSignals(irreversible=True)) is DecisionType.ONE_WAY
    assert engine.classify(
        DecisionSignals(published_contract_change=True)
    ) is DecisionType.ONE_WAY
    assert engine.classify(
        DecisionSignals(max_risk=RiskLevel.HIGH)
    ) is DecisionType.ONE_WAY
    assert engine.classify(
        DecisionSignals(max_risk=RiskLevel.MEDIUM)
    ) is DecisionType.REVERSIBLE


def test_ladder_decides_by_first_differing_criterion(engine: DecisionEngine) -> None:
    # Equal correctness; security must decide before simplicity is consulted.
    safe = DecisionOption("safe", "hardened", {
        LadderCriterion.CORRECTNESS: 1.0,
        LadderCriterion.SECURITY: 0.9,
        LadderCriterion.SIMPLICITY: 0.2,
    })
    simple = DecisionOption("simple", "clean", {
        LadderCriterion.CORRECTNESS: 1.0,
        LadderCriterion.SECURITY: 0.4,
        LadderCriterion.SIMPLICITY: 1.0,
    })
    decision = engine.choose("which approach?", (safe, simple), DecisionSignals())
    assert decision.chosen == "safe"
    assert "security" in decision.reason


def test_full_tie_resolves_alphabetically(engine: DecisionEngine) -> None:
    banana = DecisionOption("banana", "")
    apple = DecisionOption("apple", "")
    decision = engine.choose("pick one", (banana, apple), DecisionSignals())
    assert decision.chosen == "apple"
    assert "indifferent" in decision.reason


def test_type1_requires_approval(engine: DecisionEngine) -> None:
    option = DecisionOption("only", "the single path")
    decision = engine.choose(
        "adopt the storage engine?", (option,),
        DecisionSignals(new_core_dependency=True),
    )
    assert decision.decision_type is DecisionType.ONE_WAY
    assert decision.requires_approval
    reversible = engine.choose("rename a local?", (option,), DecisionSignals())
    assert not reversible.requires_approval


def test_no_options_is_an_error(engine: DecisionEngine) -> None:
    with pytest.raises(ValueError):
        engine.choose("empty?", (), DecisionSignals())


def test_missing_score_defaults_to_half(engine: DecisionEngine) -> None:
    scored = DecisionOption("scored", "", {LadderCriterion.CORRECTNESS: 0.6})
    silent = DecisionOption("silent", "")  # correctness defaults to 0.5
    decision = engine.choose("q", (scored, silent), DecisionSignals())
    assert decision.chosen == "scored"
