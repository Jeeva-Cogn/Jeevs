"""Architecture & Documentation division — specialist procedures."""

from __future__ import annotations

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    claim_artifact,
    claim_run,
    deliver,
    input_or_fail,
)


class ApiContractArchitect(Procedure):
    specialist_id = "api-contract-architect"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the resources and operations the contract must cover")
        contract = await deliver(
            work, artifact="contract.openapi.yaml",
            purpose="design-api-contract",
            inputs={"deliverable": "a complete OpenAPI document with error "
                                   "envelope, pagination, and versioning"},
        )
        fastapi = work.capability("fastapi-tools")
        claim_run(
            work, "the contract validates as OpenAPI",
            await fastapi.validate_openapi(contract),
        )
        claim_artifact(
            work, "every declared response carries a schema",
            "contract.openapi.yaml", "designed contract with full response schemas",
        )
        work.note("breaking-change ruling recorded in the contract preamble")


class DataModelArchitect(Procedure):
    specialist_id = "data-model-architect"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the domain entities, volumes, and access patterns")
        design = await deliver(
            work, artifact="schema-design.sql",
            purpose="design-relational-schema",
            inputs={"deliverable": "DDL with constraints, delete policy, and "
                                   "PII classification comments per table"},
        )
        postgres = work.capability("postgres-tools")
        claim_run(
            work, "the design DDL applies cleanly to a scratch database",
            await postgres.execute(design),
        )
        claim_artifact(
            work, "every table states purpose, key, timestamps, and delete policy",
            "schema-design.sql", "schema design with per-table documentation",
        )


class TechnicalDocumentationEngineer(Procedure):
    specialist_id = "technical-documentation-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the system or change to document and its audience")
        await deliver(
            work, artifact="document.md",
            purpose="write-technical-document",
            inputs={"deliverable": "documentation per the technical-writing "
                                   "skill: answer first, examples runnable"},
        )
        docs = work.capability("docs-tools")
        claim_run(
            work, "documented examples execute as written",
            await docs.run_examples("document.md"),
        )
        claim_run(
            work, "document links resolve",
            await docs.check_links("document.md"),
        )


PROCEDURES: tuple[type[Procedure], ...] = (
    ApiContractArchitect,
    DataModelArchitect,
    TechnicalDocumentationEngineer,
)
