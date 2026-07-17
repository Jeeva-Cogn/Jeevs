"""Learning layer: records outcomes, computes stats, advises — never trains."""

from jeevs.autonomy import ExecutionOutcome, LearningEngine
from jeevs.autonomy.learning import MIN_CONFIDENT_SAMPLES
from jeevs.intelligence import ObservationStore
from jeevs.intelligence.records import StepObservation


def outcome(model: str, provider: str, ok: bool, *, task_class="code_generation",
            attempts=1, tokens=1000, prompt="") -> ExecutionOutcome:
    return ExecutionOutcome(
        task_class=task_class, model_id=model, provider=provider,
        succeeded=ok, attempts=attempts, tokens=tokens,
        duration_seconds=1.0, prompt_id=prompt)


def test_provider_success_rates() -> None:
    eng = LearningEngine()
    for _ in range(8):
        eng.record(outcome("claude-opus-4-8", "anthropic", True))
    for _ in range(2):
        eng.record(outcome("claude-opus-4-8", "anthropic", False))
    for _ in range(5):
        eng.record(outcome("gpt-5.2", "openai", False))

    rates = {s.key: s.success_rate for s in eng.provider_success_rates()}
    assert rates["anthropic"] == 0.8
    assert rates["openai"] == 0.0
    # Worst first.
    assert eng.provider_success_rates()[0].key == "openai"


def test_routing_quality_ranks_models_for_a_task_class() -> None:
    eng = LearningEngine()
    for _ in range(6):
        eng.record(outcome("good-model", "p", True))
    for _ in range(6):
        eng.record(outcome("bad-model", "p", False))
    ranked = eng.routing_quality("code_generation")
    assert ranked[0].key == "good-model"
    assert ranked[0].success_rate == 1.0


def test_recommend_routing_is_advisory_with_evidence() -> None:
    eng = LearningEngine()
    for _ in range(6):
        eng.record(outcome("winner", "p", True))
    for _ in range(6):
        eng.record(outcome("loser", "p", False))
    rec = eng.recommend_routing("code_generation")
    assert rec.kind == "routing"
    assert rec.confidence == "high"
    assert "winner" in rec.suggestion
    assert rec.evidence["preference_order"][0] == "winner"


def test_recommend_routing_insufficient_data_is_honest() -> None:
    eng = LearningEngine()
    eng.record(outcome("m", "p", True))     # only one sample
    rec = eng.recommend_routing("code_generation")
    assert rec.confidence == "insufficient-data"
    assert "keep the current routing" in rec.suggestion


def test_recommend_retry() -> None:
    eng = LearningEngine()
    for _ in range(MIN_CONFIDENT_SAMPLES + 1):
        eng.record(outcome("m", "p", True, attempts=2))
    rec = eng.recommend_retry("code_generation")
    assert rec.confidence == "high"
    assert "attempt" in rec.suggestion
    assert rec.evidence["mean_attempts"] == 2.0


def test_prompt_effectiveness_and_recommendation() -> None:
    eng = LearningEngine()
    for _ in range(6):
        eng.record(outcome("m", "p", True, prompt="v2"))
    for _ in range(6):
        eng.record(outcome("m", "p", False, prompt="v1"))
    rec = eng.recommend_prompt()
    assert rec.confidence == "high"
    assert "v2" in rec.suggestion


def test_learn_from_intelligence_observations() -> None:
    store = ObservationStore()
    store.steps.append(StepObservation(
        directive_id="d", step_id="s", specialist_id="x",
        task_class="code_generation", model_id="claude-opus-4-8",
        succeeded=True, attempts=1, duration_ms=1200.0, tokens_spent=900,
        cognition_calls=1, capability_calls=0, skills_consumed=(),
        gate="code-change", gate_passed=True, failure_reason=""))
    eng = LearningEngine()
    count = eng.learn_from_observations(store)
    assert count == 1
    assert eng.sample_count == 1
    # Model recorded; provider blank (the observation doesn't carry it — honest).
    assert eng.model_success_rates()[0].key == "claude-opus-4-8"


def test_summary_states_it_never_trains() -> None:
    eng = LearningEngine()
    eng.record(outcome("m", "p", True))
    summary = eng.summary()
    assert summary["samples"] == 1
    assert "no model is trained" in summary["note"]
