"""The requirements engine — a product request becomes a PRD, or questions.

Same seam discipline as Prime's Advisor: the judgment-shaped operation
(understanding what a product should be) sits behind one protocol,
:class:`RequirementsAnalyst`, with two implementations:

- :class:`StructuredRequirementsAnalyst` — the deterministic floor. It
  builds the PRD strictly from what the request *declares* and returns
  specific clarification questions for anything missing. It never invents a
  requirement.
- :class:`CognitiveRequirementsAnalyst` — model-backed through the frozen
  cognition seam (:class:`jeevs.agents.CognitionProvider`). The model may
  responsibly infer conventional requirements for a well-understood product
  request, and asks clarifying questions only when the request is genuinely
  ambiguous. Malformed model output raises :class:`RequirementsError` —
  a PRD is parsed, never patched into shape.

The PRD (:class:`ProductRequirements`) is plain data with a lossless JSON
round-trip (``as_dict``/``from_dict``) so it can be checkpointed, resumed,
and shipped as a project artifact.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from jeevs.agents import CognitionProvider, CognitionRequest
from jeevs.governance import RiskLevel


class RequirementsError(RuntimeError):
    """The analyst could not produce a well-formed PRD (and said so)."""


@dataclass(frozen=True, slots=True)
class ProductRequest:
    """The operator's product request, as structured as they can make it.

    ``statement`` is the only mandatory field ("build a modern Todo
    application"). Everything else is optional declared structure the
    deterministic analyst consumes verbatim; ``answers`` carries responses
    to earlier clarification questions on resubmission.
    """

    statement: str
    project_name: str = ""
    requester: str = "operator"
    declared_requirements: tuple[str, ...] = ()
    declared_acceptance_criteria: tuple[str, ...] = ()
    declared_technical_requirements: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    answers: tuple[str, ...] = ()

    def slug(self) -> str:
        base = self.project_name or self.statement
        cleaned = "".join(c if c.isalnum() else "-" for c in base.lower())
        parts = [p for p in cleaned.split("-") if p]
        return "-".join(parts[:6]) or "project"


@dataclass(frozen=True, slots=True)
class Requirement:
    """One requirement with a stable id — architecture coverage and
    acceptance criteria reference requirements by these ids."""

    req_id: str            # "R1", "T1", ...
    statement: str
    category: str = "product"   # "product" | "technical"

    def as_dict(self) -> dict[str, str]:
        return {"req_id": self.req_id, "statement": self.statement,
                "category": self.category}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Requirement:
        return cls(req_id=str(data["req_id"]), statement=str(data["statement"]),
                   category=str(data.get("category", "product")))


@dataclass(frozen=True, slots=True)
class RiskItem:
    """One assessed risk with its mitigation."""

    risk_id: str
    description: str
    severity: RiskLevel = RiskLevel.MEDIUM
    mitigation: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"risk_id": self.risk_id, "description": self.description,
                "severity": self.severity.name.lower(), "mitigation": self.mitigation}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RiskItem:
        return cls(
            risk_id=str(data["risk_id"]),
            description=str(data["description"]),
            severity=RiskLevel[str(data.get("severity", "medium")).upper()],
            mitigation=str(data.get("mitigation", "")),
        )


@dataclass(frozen=True, slots=True)
class ProductRequirements:
    """The PRD: everything Prime needs to know before any design work."""

    project_name: str
    request_statement: str
    summary: str
    product_requirements: tuple[Requirement, ...]
    acceptance_criteria: tuple[str, ...]
    technical_requirements: tuple[Requirement, ...] = ()
    constraints: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    risks: tuple[RiskItem, ...] = ()

    def requirement_ids(self) -> tuple[str, ...]:
        return tuple(
            r.req_id for r in self.product_requirements + self.technical_requirements
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "request_statement": self.request_statement,
            "summary": self.summary,
            "product_requirements": [r.as_dict() for r in self.product_requirements],
            "acceptance_criteria": list(self.acceptance_criteria),
            "technical_requirements": [r.as_dict() for r in self.technical_requirements],
            "constraints": list(self.constraints),
            "assumptions": list(self.assumptions),
            "risks": [r.as_dict() for r in self.risks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProductRequirements:
        return cls(
            project_name=str(data["project_name"]),
            request_statement=str(data["request_statement"]),
            summary=str(data.get("summary", "")),
            product_requirements=tuple(
                Requirement.from_dict(r) for r in data.get("product_requirements", [])
            ),
            acceptance_criteria=tuple(
                str(c) for c in data.get("acceptance_criteria", [])
            ),
            technical_requirements=tuple(
                Requirement.from_dict(r) for r in data.get("technical_requirements", [])
            ),
            constraints=tuple(str(c) for c in data.get("constraints", [])),
            assumptions=tuple(str(a) for a in data.get("assumptions", [])),
            risks=tuple(RiskItem.from_dict(r) for r in data.get("risks", [])),
        )


@dataclass(frozen=True, slots=True)
class RequirementsOutcome:
    """Either a PRD or the specific questions that would produce one."""

    prd: ProductRequirements | None = None
    clarifications: tuple[str, ...] = ()

    @property
    def clear(self) -> bool:
        return self.prd is not None and not self.clarifications


class RequirementsAnalyst(Protocol):
    """The judgment seam for requirements. Implementations must never
    fabricate: a PRD comes from declared structure or a real model, and an
    un-analyzable request yields questions, not guesses."""

    async def analyze(self, request: ProductRequest) -> RequirementsOutcome: ...


def _validate_prd(prd: ProductRequirements) -> None:
    problems: list[str] = []
    if not prd.summary.strip():
        problems.append("summary is empty")
    if not prd.product_requirements:
        problems.append("no product requirements")
    if not prd.acceptance_criteria:
        problems.append("no acceptance criteria")
    ids = [r.req_id for r in prd.product_requirements + prd.technical_requirements]
    if len(ids) != len(set(ids)):
        problems.append(f"duplicate requirement ids: {sorted(ids)}")
    if any(not r.statement.strip() for r in prd.product_requirements):
        problems.append("a product requirement has an empty statement")
    if problems:
        raise RequirementsError("PRD failed validation: " + "; ".join(problems))


class StructuredRequirementsAnalyst:
    """Deterministic floor: the PRD is exactly what the request declares.

    Missing pieces produce clarification questions naming what is missing —
    the "no assumptions" rule as executable behavior.
    """

    async def analyze(self, request: ProductRequest) -> RequirementsOutcome:
        clarifications: list[str] = []
        if not request.statement.strip():
            clarifications.append("State the product request: what should be built?")
        if not request.declared_requirements:
            clarifications.append(
                "Declare the product requirements (one statement each); this "
                "analyst works only from declared structure — attach a "
                "model-backed analyst for inference from prose."
            )
        if not request.declared_acceptance_criteria:
            clarifications.append(
                "Declare the acceptance criteria: verifiable facts that mean "
                "the product is done."
            )
        if clarifications:
            return RequirementsOutcome(clarifications=tuple(clarifications))

        prd = ProductRequirements(
            project_name=request.project_name or request.slug(),
            request_statement=request.statement,
            summary=request.statement,
            product_requirements=tuple(
                Requirement(f"R{i + 1}", statement)
                for i, statement in enumerate(request.declared_requirements)
            ),
            acceptance_criteria=request.declared_acceptance_criteria,
            technical_requirements=tuple(
                Requirement(f"T{i + 1}", statement, category="technical")
                for i, statement in enumerate(request.declared_technical_requirements)
            ),
            constraints=request.constraints,
            assumptions=(),
            risks=(),
        )
        _validate_prd(prd)
        return RequirementsOutcome(prd=prd)


_PRD_SCHEMA_INSTRUCTIONS = """\
You are the requirements analyst for an autonomous engineering organization.
Produce a PRD for the product request below as STRICT JSON (no prose, no
markdown fences) matching exactly this shape:

{
  "summary": "<one-paragraph product summary>",
  "product_requirements": [{"req_id": "R1", "statement": "..."}, ...],
  "acceptance_criteria": ["<verifiable fact>", ...],
  "technical_requirements": [{"req_id": "T1", "statement": "..."}, ...],
  "constraints": ["..."],
  "assumptions": ["..."],
  "risks": [{"risk_id": "K1", "description": "...",
             "severity": "low|medium|high|critical", "mitigation": "..."}]
}

Rules:
- Infer conventional requirements for well-understood product categories;
  record every inference you rely on under "assumptions".
- Acceptance criteria must be verifiable facts, not aspirations.
- If — and only if — the request is genuinely ambiguous (contradictory, or
  missing information no convention can responsibly supply), return instead:
  {"clarifications": ["<specific question>", ...]}
"""


class CognitiveRequirementsAnalyst:
    """Model-backed analyst through the frozen cognition seam.

    The provider's output is parsed strictly; anything that is not the
    documented JSON shape raises :class:`RequirementsError`. Clarifying
    questions come back as an outcome, not an error — asking is a valid
    result, guessing is not.
    """

    def __init__(self, cognition: CognitionProvider,
                 max_output_tokens: int = 4_000) -> None:
        self._cognition = cognition
        self._max_output_tokens = max_output_tokens

    async def analyze(self, request: ProductRequest) -> RequirementsOutcome:
        response = await self._cognition.generate(CognitionRequest(
            purpose="requirements-analysis",
            method=_PRD_SCHEMA_INSTRUCTIONS,
            work_order=request.statement,
            inputs={
                "project_name": request.project_name,
                "declared_requirements": list(request.declared_requirements),
                "declared_acceptance_criteria": list(
                    request.declared_acceptance_criteria
                ),
                "declared_technical_requirements": list(
                    request.declared_technical_requirements
                ),
                "constraints": list(request.constraints),
                "answers_to_prior_questions": list(request.answers),
            },
            max_output_tokens=self._max_output_tokens,
        ))
        data = _parse_json_object(response.content, "requirements analysis")
        if "clarifications" in data:
            questions = tuple(str(q) for q in data["clarifications"] if str(q).strip())
            if not questions:
                raise RequirementsError(
                    "model returned an empty clarifications list"
                )
            return RequirementsOutcome(clarifications=questions)

        try:
            prd = ProductRequirements.from_dict({
                **data,
                "project_name": request.project_name or request.slug(),
                "request_statement": request.statement,
                # Declared constraints are the operator's word: they are
                # always kept, ahead of anything the model added.
                "constraints": list(request.constraints)
                + [c for c in data.get("constraints", [])
                   if c not in request.constraints],
            })
        except (KeyError, ValueError, TypeError) as exc:
            raise RequirementsError(
                f"model output did not match the PRD schema: {exc}"
            ) from exc
        _validate_prd(prd)
        return RequirementsOutcome(prd=prd)


def _parse_json_object(content: str, what: str) -> dict[str, Any]:
    """Strict JSON-object parsing with one tolerance: surrounding text such
    as markdown fences is stripped by locating the outermost object."""
    text = content.strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise RequirementsError(f"{what}: model output contains no JSON object")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise RequirementsError(f"{what}: model output is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RequirementsError(f"{what}: model output is not a JSON object")
    return data
