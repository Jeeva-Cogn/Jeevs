"""Intelligence division — specialist procedures."""

from __future__ import annotations

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    claim_artifact,
    claim_run,
    deliver,
    input_or_fail,
)


class PromptSystemsEngineer(Procedure):
    specialist_id = "prompt-systems-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the target behavior and representative eval inputs")
        template = await deliver(
            work, artifact="prompt_template.py",
            purpose="author-prompt-template",
            inputs={"deliverable": "a named, versioned template in the house "
                                   "shape with delimited untrusted slots"},
        )
        ai = work.capability("ai-tools")
        claim_run(
            work, "the eval set passes on the new template",
            await ai.run_eval("eval-set", template),
        )
        claim_artifact(
            work, "untrusted content is delimited and framed (PRM-7)",
            "prompt_template.py", "template with injection framing around data slots",
        )


class ModelIntegrationEngineer(Procedure):
    specialist_id = "model-integration-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the output schema consumers require")
        await deliver(
            work, artifact="integration_layer.py",
            purpose="implement-model-integration",
            inputs={"deliverable": "wrapper with timeout, bounded jittered "
                                   "retries, schema-validated parsing, typed failures"},
        )
        python = work.capability("python-tools")
        claim_run(
            work, "malformed/timeout/rate-limit fixture tests pass",
            await python.run_tests("."),
        )
        claim_run(work, "types clean on the integration layer",
                  await python.typecheck("."))


class RetrievalSystemsEngineer(Procedure):
    specialist_id = "retrieval-systems-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the corpus characteristics and labeled query set")
        await deliver(
            work, artifact="retrieval_pipeline.py",
            purpose="build-retrieval-pipeline",
            inputs={"deliverable": "structure-aware chunking with provenance, "
                                   "hybrid retrieval, measured on the labeled set"},
        )
        ai = work.capability("ai-tools")
        claim_run(
            work, "retrieval quality measured on the labeled set",
            await ai.measure_retrieval("labeled-set"),
        )


class ContextOptimizationEngineer(Procedure):
    specialist_id = "context-optimization-engineer"

    async def run(self, work: WorkContext) -> None:
        data = input_or_fail(work, "assembly drop-lists correlated with outcomes")
        await deliver(
            work, artifact="context-analysis.md",
            purpose="analyze-context-quality",
            inputs={"assembly_data": data,
                    "deliverable": "recommendations, each citing the outcome "
                                   "data behind it; A/B adoption plan"},
        )
        claim_artifact(
            work, "every recommendation cites observed outcome data",
            "context-analysis.md", "analysis linking recommendations to data",
        )


class TokenOptimizationEngineer(Procedure):
    specialist_id = "token-optimization-engineer"

    async def run(self, work: WorkContext) -> None:
        data = input_or_fail(work, "ledger aggregates and estimates-vs-actuals")
        await deliver(
            work, artifact="spend-analysis.md",
            purpose="analyze-token-economics",
            inputs={"ledger_data": data,
                    "deliverable": "findings with reproducible ledger lineage; "
                                   "calibration and routing PROPOSALS only"},
        )
        claim_artifact(
            work, "every figure is reproducible from cited ledger artifacts",
            "spend-analysis.md", "spend analysis with source aggregates cited",
        )
        work.note("routing changes proposed, never applied (standing rule)")


PROCEDURES: tuple[type[Procedure], ...] = (
    PromptSystemsEngineer,
    ModelIntegrationEngineer,
    RetrievalSystemsEngineer,
    ContextOptimizationEngineer,
    TokenOptimizationEngineer,
)
