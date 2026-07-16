"""Platform & Production division — specialist procedures."""

from __future__ import annotations

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    claim_artifact,
    claim_run,
    deliver,
    input_or_fail,
)


class ContainerizationEngineer(Procedure):
    specialist_id = "containerization-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the service's runtime requirements")
        await deliver(
            work, artifact="Dockerfile",
            purpose="author-container-build",
            inputs={"deliverable": "multi-stage, non-root, runtime-injected "
                                   "config, digest-pinned base"},
        )
        docker = work.capability("docker-tools")
        claim_run(work, "the image builds from a clean checkout",
                  await docker.build_image("service:candidate", "."))
        claim_run(
            work, "the container starts and passes its health probe",
            await docker.run_container("service:candidate", "healthcheck"),
        )


class CiPipelineEngineer(Procedure):
    specialist_id = "ci-pipeline-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the committed tooling the pipeline must mirror")
        pipeline = await deliver(
            work, artifact="checks.yml",
            purpose="author-ci-pipeline",
            inputs={"deliverable": "SHA-pinned actions, minimal permissions, "
                                   "lockfile-keyed caches, one shared check target"},
        )
        ci = work.capability("ci-tools")
        claim_run(work, "the pipeline configuration validates",
                  await ci.validate_config(pipeline))
        claim_artifact(
            work, "CI invokes the same target developers run (parity)",
            "checks.yml", "workflow invoking the shared check target",
        )


class ReleaseOrchestrationEngineer(Procedure):
    specialist_id = "release-orchestration-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the release scope and the green commit")
        await deliver(
            work, artifact="release-record.md",
            purpose="orchestrate-release",
            inputs={"deliverable": "consumer changelog, promotion record "
                                   "(tag->digest->env), numeric rollback trigger"},
        )
        release = work.capability("release-tools")
        claim_run(work, "the release is tagged from the green commit",
                  await release.tag("candidate", "release per record"))
        claim_run(
            work, "post-release verification captured (deployed != verified)",
            await release.verify_artifact("candidate"),
        )


class ObservabilityEngineer(Procedure):
    specialist_id = "observability-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the surfaces and their stated budgets")
        await deliver(
            work, artifact="telemetry_wiring.py",
            purpose="wire-observability",
            inputs={"deliverable": "structured events with ids, canonical "
                                   "metric names, correlation propagation, "
                                   "budget-encoded alerts"},
        )
        observability = work.capability("observability-tools")
        claim_run(
            work, "emitted telemetry matches the canonical naming scheme",
            await observability.capture_telemetry("exercise touched surfaces"),
        )


class LoadCapacityEngineer(Procedure):
    specialist_id = "load-capacity-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the stated budgets and expected load profile")
        load = work.capability("load-test-tools")
        run = claim_run(
            work, "p95/p99 captured under the stated workload mix",
            await load.run_load("declared-profile"),
        )
        await deliver(
            work, artifact="capacity-report.md",
            purpose="analyze-load-results",
            inputs={"percentiles": run.data or {"summary": run.summary},
                    "deliverable": "verdict vs budget, the limiting resource "
                                   "named from paired telemetry, routed recommendations"},
        )
        claim_artifact(
            work, "the limiting resource is named with its telemetry",
            "capacity-report.md", "capacity analysis with saturation attribution",
        )


class DatabaseReliabilityEngineer(Procedure):
    specialist_id = "database-reliability-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the data policies (retention, RPO/RTO) and topology")
        await deliver(
            work, artifact="operations-runbook.md",
            purpose="configure-database-operations",
            inputs={"deliverable": "pool math against max_connections, backup "
                                   "schedule to RPO, numbered restore runbook"},
        )
        postgres = work.capability("postgres-tools")
        claim_run(
            work, "the restore rehearsal executed with verification queries",
            await postgres.execute("-- restore rehearsal verification script"),
        )


class ResilienceEngineer(Procedure):
    specialist_id = "resilience-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the dependency graph and current failure behavior")
        await deliver(
            work, artifact="resilience_layer.py",
            purpose="implement-resilience-patterns",
            inputs={"deliverable": "nested timeout budgets, bounded jittered "
                                   "idempotent retries, evented breakers, "
                                   "induced-failure tests (slow-not-down included)"},
        )
        python = work.capability("python-tools")
        claim_run(
            work, "induced-failure tests observe the designed behavior",
            await python.run_tests("."),
        )


PROCEDURES: tuple[type[Procedure], ...] = (
    ContainerizationEngineer,
    CiPipelineEngineer,
    ReleaseOrchestrationEngineer,
    ObservabilityEngineer,
    LoadCapacityEngineer,
    DatabaseReliabilityEngineer,
    ResilienceEngineer,
)
