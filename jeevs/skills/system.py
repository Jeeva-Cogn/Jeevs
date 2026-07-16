"""Skill system — versioned, reusable procedures.

A skill is *how the OS does a recurring kind of work*: a written procedure
("release a FastAPI service", "set up a Flutter CI pipeline", "review an
Android PR") with declared inputs, outputs, and the quality gate its result
must pass. Skills differ from plugins — plugins add capabilities (code),
skills add methodology (procedure). A skill executes as a workflow whose
steps follow the skill's instruction body.

A skill is a directory under a configured skill root containing
``skill.yaml`` (validated against :class:`SkillManifest`) and
``instructions.md`` (the procedure itself, written for the model that will
execute it).

Skills are the promotion target of procedural memory: when consolidation
finds a procedure that keeps succeeding, it drafts a skill from it for human
review. Success statistics flow back the other way — every skill invocation
reports its outcome, and a skill whose success rate degrades is flagged for
revision by the metrics system.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from jeevs.knowledge import KnowledgeDomain
from jeevs.routing import TaskClass


class SkillInput(BaseModel):
    """One declared parameter of a skill."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    description: str
    required: bool = True


class SkillManifest(BaseModel):
    """Schema of ``skill.yaml``."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9-]{2,63}$")
    name: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(description="When to use this skill, one paragraph")
    domain: KnowledgeDomain
    task_class: TaskClass = Field(
        description="Routing class for steps executing this skill"
    )
    inputs: list[SkillInput] = Field(default_factory=list)
    produces: str = Field(description="What a successful run delivers")
    gate: str | None = Field(
        default=None, description="Quality gate the deliverable must pass"
    )
    # Relative path of the instruction body within the skill directory.
    instructions_file: str = "instructions.md"


class SkillState(StrEnum):
    DRAFT = "draft"          # proposed (e.g. from procedural memory), unreviewed
    ACTIVE = "active"        # reviewed and invocable
    DEPRECATED = "deprecated"  # kept for audit; not offered for new work


class SkillRecord(BaseModel):
    """Registry entry: manifest + lifecycle + running effectiveness stats."""

    manifest: SkillManifest
    state: SkillState
    path: str
    invocations: int = 0
    successes: int = 0

    @property
    def success_rate(self) -> float:
        return self.successes / self.invocations if self.invocations else 0.0
