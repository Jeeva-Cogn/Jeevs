"""Typed configuration schema for the whole operating system.

One pydantic model tree (:class:`JeevsConfig`) is the single source of truth
for every tunable in the OS. Subsystems receive their own section at boot and
never read raw files or environment variables themselves — that keeps the
full configuration surface documented, validated, and diffable in one place.

The schema is intentionally strict (``extra="forbid"``): a typo in
``jeevs.config.yaml`` is a boot error, not a silently ignored key.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KernelConfig(_Section):
    """Identity and runtime-state location."""

    instance_name: str = "jeevs"
    # All mutable runtime state (memory stores, event log, metrics) lives
    # under this directory; it is created at boot and is git-ignored.
    state_dir: Path = Path(".jeevs")
    log_level: str = "INFO"


class GovernanceConfig(_Section):
    """Risk posture for the policy engine."""

    # Actions at or above this risk level escalate to the user instead of
    # executing autonomously: "low" | "medium" | "high" | "critical".
    escalation_threshold: str = "high"
    # Paths outside the workspace are always denied for writes regardless of
    # any other policy.
    workspace_root: Path = Path(".")
    audit_all_decisions: bool = True


class TokenConfig(_Section):
    """Budgets and compaction thresholds for the token engine."""

    session_budget: int = 2_000_000          # total tokens per user session
    task_budget: int = 400_000               # per delegated task
    warn_fraction: float = 0.75              # emit tokens.budget.threshold
    compaction_trigger_fraction: float = 0.85  # start context compaction


class ContextConfig(_Section):
    """Context assembly limits."""

    max_context_tokens: int = 160_000        # hard ceiling per model call
    reserved_output_tokens: int = 16_000     # held back for the response
    min_relevance: float = 0.35              # items scoring lower are dropped


class MemoryConfig(_Section):
    """Retention for the three memory kinds."""

    episodic_retention_days: int = 90
    semantic_review_after_writes: int = 50   # consolidation cadence
    store_backend: str = "sqlite"            # Phase 1 reference backend


class RoutingConfig(_Section):
    """Model routing defaults; the full routing table lives in code

    (jeevs.routing) and this section only tunes its behavior."""

    default_model: str = "claude-sonnet-5"
    allow_fallback: bool = True
    max_fallback_depth: int = 2


class WorkflowConfig(_Section):
    max_concurrent_steps: int = 4
    step_timeout_seconds: int = 1_800
    max_step_retries: int = 2


class ExtensionConfig(_Section):
    """Plugin and skill discovery roots (repo-relative)."""

    plugin_dirs: list[Path] = Field(default_factory=lambda: [Path("plugins")])
    skill_dirs: list[Path] = Field(default_factory=lambda: [Path("skills")])
    # Plugins not on this list load disabled and must be enabled explicitly.
    trusted_plugins: list[str] = Field(default_factory=list)


class KnowledgeConfig(_Section):
    knowledge_dirs: list[Path] = Field(default_factory=lambda: [Path("knowledge")])
    chunk_target_tokens: int = 700


class MetricsConfig(_Section):
    enabled: bool = True
    flush_interval_seconds: int = 30


class QualityConfig(_Section):
    """Which severity of gate failure blocks a deliverable."""

    blocking_severity: str = "error"         # "error" blocks; "warning" reports
    require_verification_evidence: bool = True


class PrimeConfig(_Section):
    """Prime — objective intake, planning estimates, and approval ceilings."""

    # Plans whose safety-adjusted token estimate exceeds this ceiling require
    # operator approval before execution, regardless of risk.
    auto_approve_token_ceiling: int = 200_000
    # Estimation defaults applied when a work item does not declare its own.
    default_step_context_tokens: int = 24_000
    default_step_output_tokens: int = 8_000
    # Multiplier applied to raw plan estimates before budgets are opened —
    # estimates are optimistic; budgets must not be.
    estimate_safety_factor: float = 1.25
    # Directives Prime will run concurrently; further submissions are refused
    # (not queued) so backpressure is visible to the operator.
    max_active_directives: int = 4


class JeevsConfig(BaseModel):
    """Root configuration object handed to the kernel at boot."""

    model_config = ConfigDict(extra="forbid")

    kernel: KernelConfig = Field(default_factory=KernelConfig)
    governance: GovernanceConfig = Field(default_factory=GovernanceConfig)
    tokens: TokenConfig = Field(default_factory=TokenConfig)
    context: ContextConfig = Field(default_factory=ContextConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    workflow: WorkflowConfig = Field(default_factory=WorkflowConfig)
    extensions: ExtensionConfig = Field(default_factory=ExtensionConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)
    prime: PrimeConfig = Field(default_factory=PrimeConfig)
