"""Jeevs Software — an AI Software Engineering Operating System.

The ``jeevs`` package is the OS itself: a kernel plus sixteen subsystems that
together govern how AI engineering work is planned, executed, verified, and
remembered. Phase 1 ships the architecture: the kernel, every subsystem's
public contract (types, protocols, and working core primitives), and the
governance model. Specialist agents (Phase 2) plug into these contracts; they
do not define them.

Subsystem map (import paths are stable public API):

- ``jeevs.kernel``       — boot lifecycle, subsystem registry, health.
- ``jeevs.config``       — layered configuration (defaults < file < env).
- ``jeevs.events``       — async event bus; the OS nervous system.
- ``jeevs.hooks``        — interception points around every privileged action.
- ``jeevs.governance``   — policy engine; allow / deny / escalate decisions.
- ``jeevs.context``      — context engine; assembles model-ready working sets.
- ``jeevs.memory``       — episodic / semantic / procedural memory stores.
- ``jeevs.tokens``       — token budgets, ledger, compaction thresholds.
- ``jeevs.workflow``     — typed multi-step workflow execution.
- ``jeevs.routing``      — task-class → model routing with fallback chains.
- ``jeevs.plugins``      — packaged capability extensions (manifest-driven).
- ``jeevs.skills``       — reusable procedure definitions (manifest-driven).
- ``jeevs.knowledge``    — curated engineering knowledge index.
- ``jeevs.metrics``      — counters, gauges, histograms; canonical names.
- ``jeevs.verification`` — evidence-based claim checking.
- ``jeevs.quality``      — quality gates that block substandard output.
- ``jeevs.prime``        — the Executive Engineering Director: plans,
  delegates, verifies, decides, coordinates, reports. Never implements.
"""

__version__ = "0.1.0"

# Names of every subsystem the kernel is expected to bring up, in dependency
# order. jeevs.kernel.lifecycle uses this as the canonical boot manifest.
SUBSYSTEM_BOOT_ORDER: tuple[str, ...] = (
    "config",
    "events",
    "hooks",
    "metrics",
    "governance",
    "tokens",
    "memory",
    "knowledge",
    "context",
    "routing",
    "skills",
    "plugins",
    "workflow",
    "verification",
    "quality",
    "prime",
)
