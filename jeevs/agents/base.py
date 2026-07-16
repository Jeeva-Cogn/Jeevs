"""The specialist execution base — one lifecycle, thirty-five behaviors.

:class:`SpecialistExecutor` is the production ``StepExecutor`` every
specialist implementation shares. It owns everything the rules require of
*all* specialists — construction validation, input validation, skill
consumption, capability permissioning, budget metering, evidence
enforcement, structured output — so that per-specialist :class:`Procedure`s
contain only the work that distinguishes them. Duplicated lifecycle logic
across specialists is therefore structurally impossible.

Hard rules, enforced here:

- **No planning/orchestration**: a procedure receives one step and returns
  one work product; there is no API to reach other steps, other
  specialists, or Prime.
- **Budgets are ceilings**: token usage (capability + cognition) beyond
  ``spec.token_budget`` and cognition calls beyond the reasoning allowance
  raise — the attempt fails honestly instead of overspending.
- **Claims need evidence**: a claim without at least one evidence record,
  or evidence of a kind the spec does not declare, fails finalization.
- **Stop after success**: the procedure's return ends the attempt; the
  executor finalizes immediately and reports remaining budget unspent.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from jeevs.agents.capabilities import CapabilityKit, ToolRun
from jeevs.agents.cognition import CognitionProvider, CognitionRequest
from jeevs.organization import SpecialistSpec
from jeevs.organization.binding import SPECIALIST_TAG
from jeevs.organization.model import ReasoningBudget
from jeevs.skills import Composition
from jeevs.verification import EvidenceKind
from jeevs.workflow import StepState, WorkflowRun

# Cognition calls permitted per attempt, by reasoning tier.
REASONING_ALLOWANCE: dict[ReasoningBudget, int] = {
    ReasoningBudget.MINIMAL: 1,
    ReasoningBudget.STANDARD: 2,
    ReasoningBudget.DEEP: 4,
}

# Skill sections a specialist consumes as its method, in priority order.
METHOD_SECTIONS: tuple[str, ...] = (
    "Purpose", "Scope", "Standards", "Patterns", "Anti-patterns",
    "Templates", "Checklist", "Validation",
)


class SpecialistConstructionError(ValueError):
    """The injected configuration contradicts the specialist's spec."""


class WorkOrderError(RuntimeError):
    """The step's inputs are insufficient to perform the work."""


class BudgetViolation(RuntimeError):
    """Token or reasoning budget would be exceeded; the attempt stops."""


class EvidenceViolation(RuntimeError):
    """A claim lacks evidence, or evidence of an undeclared kind was used."""


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    kind: EvidenceKind
    summary: str
    reference: str = ""            # command / artifact name / locator


@dataclass(slots=True)
class WorkProduct:
    """What a procedure produced; the executor finalizes it into output."""

    artifacts: dict[str, str] = field(default_factory=dict)
    claims: list[str] = field(default_factory=list)
    evidence: dict[str, list[EvidenceRecord]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class WorkContext:
    """The procedure's entire world: spec, skills, inputs, capabilities,

    cognition, and metered budgets. Nothing else is reachable."""

    def __init__(
        self,
        spec: SpecialistSpec,
        composition: Composition,
        kit: CapabilityKit,
        cognition: CognitionProvider,
        work_order: str,
        dependency_outputs: dict[str, dict[str, Any]],
    ) -> None:
        self.spec = spec
        self.work_order = work_order
        self.dependency_outputs = dependency_outputs
        self._composition = composition
        self._kit = kit
        self._cognition = cognition
        self.product = WorkProduct()
        self.tokens_spent = 0
        self.cognition_calls = 0
        self.capability_calls = 0
        self.skills_consumed: list[str] = []

    # -- skills ---------------------------------------------------------------

    def method(self, sections: tuple[str, ...] = METHOD_SECTIONS) -> str:
        """The specialist's method: its skill composition's chosen sections,

        in dependency order, bounded by the context budget (chars ≈ 4/token).
        Knowledge is consumed from skills — never restated in procedures."""
        budget_chars = self.spec.context_budget * 4
        parts: list[str] = []
        used = 0
        for package in self._composition.ordered:
            body = [f"# Skill: {package.manifest.name} v{package.version}"]
            for section in sections:
                content = package.sections.get(section, "")
                if content:
                    body.append(f"## {section}\n{content}")
            text = "\n".join(body)
            if used + len(text) > budget_chars:
                text = text[: max(0, budget_chars - used)]
            if text:
                parts.append(text)
                used += len(text)
                if package.skill_id not in self.skills_consumed:
                    self.skills_consumed.append(package.skill_id)
            if used >= budget_chars:
                break
        return "\n\n".join(parts)

    # -- cognition (metered) ----------------------------------------------------

    async def generate(self, purpose: str, *, inputs: dict[str, Any] | None = None,
                       sections: tuple[str, ...] = METHOD_SECTIONS,
                       max_output_tokens: int | None = None) -> str:
        allowance = REASONING_ALLOWANCE[self.spec.reasoning]
        if self.cognition_calls >= allowance:
            raise BudgetViolation(
                f"reasoning budget exhausted: {self.spec.reasoning.value} tier "
                f"permits {allowance} cognition call(s)"
            )
        self.cognition_calls += 1
        response = await self._cognition.generate(CognitionRequest(
            purpose=purpose,
            method=self.method(sections),
            work_order=self.work_order,
            inputs=dict(inputs or {}),
            max_output_tokens=min(
                max_output_tokens or self.spec.token_budget,
                self.spec.token_budget - self.spec.context_budget,
            ),
        ))
        self._charge(response.input_tokens + response.output_tokens)
        return response.content

    # -- capabilities (permissioned + counted) ------------------------------------

    def capability(self, plugin_id: str) -> Any:
        return self._kit.get(plugin_id, self.spec.plugins)

    def record_tool_run(self, claim: str | None, run: ToolRun) -> ToolRun:
        """Attach a tool run as evidence (optionally backing a claim)."""
        self.capability_calls += 1
        record = EvidenceRecord(run.evidence_kind, run.summary, run.command)
        if claim is not None:
            self.product.evidence.setdefault(claim, []).append(record)
        else:
            self.product.evidence.setdefault("__unclaimed__", []).append(record)
        return run

    # -- product assembly ----------------------------------------------------------

    def add_artifact(self, name: str, content: str) -> None:
        self.product.artifacts[name] = content

    def claim(self, statement: str, *evidence: EvidenceRecord) -> None:
        self.product.claims.append(statement)
        if evidence:
            self.product.evidence.setdefault(statement, []).extend(evidence)

    def evidence_from_artifact(self, name: str, summary: str) -> EvidenceRecord:
        if name not in self.product.artifacts:
            raise EvidenceViolation(f"artifact {name!r} does not exist yet")
        return EvidenceRecord(EvidenceKind.FILE, summary, f"artifact:{name}")

    def note(self, line: str) -> None:
        self.product.notes.append(line)

    def _charge(self, tokens: int) -> None:
        if self.tokens_spent + tokens > self.spec.token_budget:
            raise BudgetViolation(
                f"token budget exceeded: {self.tokens_spent + tokens} > "
                f"{self.spec.token_budget}"
            )
        self.tokens_spent += tokens


class Procedure:
    """Base for per-specialist behavior. Subclasses set ``specialist_id``

    and implement :meth:`run`; they never see the run, other steps, or any
    orchestration surface."""

    specialist_id: str = ""

    async def run(self, work: WorkContext) -> None:
        raise NotImplementedError


class SpecialistExecutor:
    """The production StepExecutor for one specialist."""

    def __init__(
        self,
        spec: SpecialistSpec,
        composition: Composition,
        kit: CapabilityKit,
        cognition: CognitionProvider,
        procedure: Procedure,
    ) -> None:
        if procedure.specialist_id != spec.specialist_id:
            raise SpecialistConstructionError(
                f"procedure {procedure.specialist_id!r} injected into "
                f"executor for {spec.specialist_id!r}"
            )
        composed = {p.skill_id for p in composition.ordered}
        missing = set(spec.skills) - composed
        if missing:
            raise SpecialistConstructionError(
                f"{spec.specialist_id}: skill composition missing {sorted(missing)}"
            )
        for plugin_id in spec.plugins:
            if not kit.provides(plugin_id):
                raise SpecialistConstructionError(
                    f"{spec.specialist_id}: required capability {plugin_id!r} "
                    "not provided by the injected kit"
                )
        if spec.token_budget <= 0 or spec.context_budget <= 0:
            raise SpecialistConstructionError(
                f"{spec.specialist_id}: budgets must be positive"
            )
        self._spec = spec
        self._composition = composition
        self._kit = kit
        self._cognition = cognition
        self._procedure = procedure

    async def execute(self, run: WorkflowRun, step: StepState) -> dict[str, Any]:
        started = time.monotonic()
        work_order = SPECIALIST_TAG.sub("", step.spec.description).strip()
        if not work_order:
            raise WorkOrderError(
                f"{self._spec.specialist_id}: the step carries no work order"
            )
        dependency_outputs = {
            dep: dict(run.steps[dep].output)
            for dep in step.spec.depends_on
            if dep in run.steps
        }
        work = WorkContext(
            spec=self._spec,
            composition=self._composition,
            kit=self._kit,
            cognition=self._cognition,
            work_order=work_order,
            dependency_outputs=dependency_outputs,
        )
        await self._procedure.run(work)
        return self._finalize(work, time.monotonic() - started)

    def _finalize(self, work: WorkContext, duration: float) -> dict[str, Any]:
        product = work.product
        declared = set(self._spec.evidence)
        for claim in product.claims:
            records = product.evidence.get(claim, ())
            if not records:
                raise EvidenceViolation(
                    f"{self._spec.specialist_id}: claim without evidence: {claim!r}"
                )
            undeclared = {r.kind for r in records} - declared
            if undeclared:
                raise EvidenceViolation(
                    f"{self._spec.specialist_id}: evidence kinds "
                    f"{sorted(k.value for k in undeclared)} not declared in the spec"
                )
        if not product.claims:
            raise EvidenceViolation(
                f"{self._spec.specialist_id}: work concluded without a single "
                "verifiable claim — unverifiable work is unfinished work"
            )
        evidence_bundle = [
            {"claim": claim, "kind": record.kind.value,
             "summary": record.summary, "reference": record.reference}
            for claim, records in product.evidence.items()
            if claim != "__unclaimed__"
            for record in records
        ]
        return {
            "result": dict(product.artifacts),
            "claims": list(product.claims),
            "evidence": evidence_bundle,
            "verification": {
                "required": list(self._spec.verification_requirements),
                "gates": list(self._spec.gates),
                "evidence_kinds": sorted({e["kind"] for e in evidence_bundle}),
            },
            "usage": {
                "input_tokens": min(work.tokens_spent, self._spec.context_budget),
                "output_tokens": max(0, work.tokens_spent - self._spec.context_budget),
            },
            "metrics": {
                "duration_ms": round(duration * 1000, 1),
                "cognition_calls": work.cognition_calls,
                "capability_calls": work.capability_calls,
                "tokens_spent": work.tokens_spent,
                "budget_remaining": self._spec.token_budget - work.tokens_spent,
            },
            "skills_consumed": list(work.skills_consumed),
            "summary": self._summary(work),
        }

    def _summary(self, work: WorkContext) -> str:
        product = work.product
        parts = [
            f"{self._spec.name}: {len(product.artifacts)} artifact(s), "
            f"{len(product.claims)} claim(s), "
            f"{work.tokens_spent}/{self._spec.token_budget} tokens"
        ]
        parts.extend(product.notes[:3])
        return " | ".join(parts)
