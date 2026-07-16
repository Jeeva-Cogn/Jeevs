"""Backend Engineering division — specialist procedures."""

from __future__ import annotations

import json

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    ProcedureFailure,
    claim_run,
    deliver,
    input_or_fail,
)


async def _probe_plan(work: WorkContext, purpose: str, requirement: str) -> list[dict]:
    """Second cognition pass: derive the probe plan (method/path/status) the

    implementation must satisfy — from the work, never invented statically."""
    raw = await work.generate(
        purpose,
        inputs={"deliverable": "a JSON array of probes: "
                               '[{"method","path","expected_status"}] — '
                               + requirement},
        sections=("Validation", "Checklist"),
        max_output_tokens=1_000,
    )
    try:
        plan = json.loads(raw)
        assert isinstance(plan, list) and plan
        return plan
    except (json.JSONDecodeError, AssertionError) as exc:
        raise ProcedureFailure(f"probe plan unusable: {exc}") from exc


async def _run_probes(work: WorkContext, plan: list[dict], claim_prefix: str) -> None:
    fastapi = work.capability("fastapi-tools")
    for probe in plan:
        claim_run(
            work,
            f"{claim_prefix}: {probe['method']} {probe['path']} "
            f"-> {probe['expected_status']}",
            await fastapi.probe(
                str(probe["method"]), str(probe["path"]), int(probe["expected_status"])
            ),
        )


class PythonDomainModelingEngineer(Procedure):
    specialist_id = "python-domain-modeling-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the domain rules and the settled designs to model")
        await deliver(
            work, artifact="domain_module.py",
            purpose="implement-domain-model",
            inputs={"deliverable": "typed domain modules with tests that try "
                                   "to break the invariants"},
        )
        python = work.capability("python-tools")
        claim_run(work, "tests pass on the touched packages",
                  await python.run_tests("."))
        claim_run(work, "mypy --strict clean", await python.typecheck("."))


class AsyncConcurrencyEngineer(Procedure):
    specialist_id = "async-concurrency-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the concurrency defect or async surface under work")
        await deliver(
            work, artifact="concurrency_fix.py",
            purpose="fix-async-concurrency",
            inputs={"deliverable": "the corrected structure plus the "
                                   "reproducing test that fails before it"},
        )
        python = work.capability("python-tools")
        claim_run(
            work, "the reproducing test passes with the fix in place",
            await python.run_tests("."),
        )
        claim_run(work, "no blocking-call findings on touched paths",
                  await python.lint("."))


class FastapiRuntimeSpecialist(Procedure):
    specialist_id = "fastapi-runtime-specialist"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the contract (or resource) the endpoints implement")
        await deliver(
            work, artifact="service_module.py",
            purpose="implement-fastapi-endpoints",
            inputs={"deliverable": "routers + models per the contract, "
                                   "handlers thin, errors enveloped"},
        )
        plan = await _probe_plan(
            work, "derive-endpoint-probes",
            "one probe per declared route: the success shape and each declared error",
        )
        python = work.capability("python-tools")
        claim_run(work, "HTTP-surface tests pass", await python.run_tests("."))
        await _run_probes(work, plan, "route conforms")


class AuthenticationSystemsEngineer(Procedure):
    specialist_id = "authentication-systems-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the identity requirements and provider in play")
        await deliver(
            work, artifact="auth_flow.py",
            purpose="implement-authentication-flow",
            inputs={"deliverable": "protocol-based flows via maintained "
                                   "libraries; denial paths designed"},
        )
        plan = await _probe_plan(
            work, "derive-denial-probes",
            "denial probes expecting 401: absent, malformed, expired, revoked",
        )
        python = work.capability("python-tools")
        claim_run(work, "auth flow tests pass (expiry and revocation included)",
                  await python.run_tests("."))
        await _run_probes(work, plan, "denial path holds")


class AuthorizationAccessControlEngineer(Procedure):
    specialist_id = "authorization-access-control-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the resources and ownership rules to enforce")
        await deliver(
            work, artifact="access_control.py",
            purpose="implement-access-control",
            inputs={"deliverable": "one decision function, object-level "
                                   "checks, tenancy in predicates"},
        )
        plan = await _probe_plan(
            work, "derive-authz-denial-matrix",
            "the forbidden cells: cross-tenant and role-exceeding probes (403/404)",
        )
        python = work.capability("python-tools")
        claim_run(work, "the denial-matrix suite passes", await python.run_tests("."))
        await _run_probes(work, plan, "forbidden access denied")


class DatabaseQueryOptimizationEngineer(Procedure):
    specialist_id = "database-query-optimization-engineer"

    async def run(self, work: WorkContext) -> None:
        query = input_or_fail(work, "the slow query with timings and volumes")
        postgres = work.capability("postgres-tools")
        before = claim_run(
            work, "the pre-change plan is captured on realistic volume",
            await postgres.explain(query),
        )
        change = await deliver(
            work, artifact="optimization.sql",
            purpose="optimize-query",
            inputs={"plan_before": before.output or before.summary,
                    "deliverable": "the index/rewrite with its justification "
                                   "naming the query it serves"},
        )
        claim_run(work, "the optimization applies cleanly",
                  await postgres.execute(change))
        after = claim_run(
            work, "the post-change plan is captured",
            await postgres.explain(query),
        )
        work.add_artifact(
            "plan-comparison.txt",
            f"BEFORE:\n{before.output or before.summary}\n\n"
            f"AFTER:\n{after.output or after.summary}",
        )
        work.note("improvement stated numerically in plan-comparison.txt")


class SchemaMigrationEngineer(Procedure):
    specialist_id = "schema-migration-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the target schema design and deployment topology")
        await deliver(
            work, artifact="migration.py",
            purpose="author-schema-migration",
            inputs={"deliverable": "an Alembic revision sequenced "
                                   "expand-migrate-contract with a real downgrade"},
        )
        postgres = work.capability("postgres-tools")
        claim_run(work, "upgrade applies cleanly on the rehearsal copy",
                  await postgres.run_alembic("upgrade head"))
        claim_run(work, "downgrade applies cleanly (rollback rehearsed)",
                  await postgres.run_alembic("downgrade -1"))
        work.note("rehearsal record captured per MIG-6")


PROCEDURES: tuple[type[Procedure], ...] = (
    PythonDomainModelingEngineer,
    AsyncConcurrencyEngineer,
    FastapiRuntimeSpecialist,
    AuthenticationSystemsEngineer,
    AuthorizationAccessControlEngineer,
    DatabaseQueryOptimizationEngineer,
    SchemaMigrationEngineer,
)
