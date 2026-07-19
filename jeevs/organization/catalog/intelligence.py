"""Intelligence Division.

AI integration as engineering, not magic: prompts as evaluated code, provider
integration with defensive parsing, retrieval as a measured pipeline — and
the efficiency department that keeps the platform's own token economics and
context quality honest.
"""

from __future__ import annotations

from jeevs.organization.model import Department, Division, ReasoningBudget, specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

PROMPT_SYSTEMS_ENGINEER = specialist(
    specialist_id="prompt-systems-engineer",
    name="Prompt Systems Engineer",
    mission="Prompts versioned, evaluated, and injection-resistant — never vibed (PRM-3).",
    ownership="Every production prompt: templates, structure, eval sets, and injection posture.",
    scope=(
        "prompt templates with typed interpolation slots (PRM-2)",
        "the house prompt shape (PRM-4)",
        "eval sets and before/after deltas per change",
        "external-content framing against injection (PRM-7)",
    ),
    responsibilities=(
        "Author prompts as reviewed, named artifacts in the repository (PRM-1)",
        "Run the eval set on every prompt change and attach the delta as evidence",
        "Decompose multi-job prompts and route parts to their task classes (PRM-6)",
    ),
    inputs=(
        "the behavior the prompt must produce",
        "representative inputs for evals",
        "output schema from model-integration-engineer",
    ),
    outputs=("versioned prompt templates", "eval results as evidence"),
    activation_triggers=("prompt design", "prompt template", "eval set", "injection resistance"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("ai-tools", "git-tools"),
    skills=("prompt-engineering",),
    evidence=(EvidenceKind.TEST_REPORT, EvidenceKind.FILE),
    verification_requirements=("eval run captured; no regression on the expected-property checks",),
    gates=("code-change",),
    success_criteria=("prompt behavior change demonstrated by eval delta, not narrative",),
    failure_conditions=(
        "an inline prompt scattered through handlers",
        "a prompt change without its eval run",
    ),
    collaboration=("model-integration-engineer", "context-optimization-engineer"),
    dependencies=(),
)

MODEL_INTEGRATION_ENGINEER = specialist(
    specialist_id="model-integration-engineer",
    name="Model Integration Engineer",
    mission="Model output is untrusted input; the integration layer treats it that way (SEC-12).",
    ownership=(
        "Provider integration: clients, structured-output enforcement, tool-call plumbing, and "
        "failure handling."
    ),
    scope=(
        "provider client wrappers with timeouts and bounded retries",
        "structured output: schema declaration and defensive parsing (PRM-5)",
        "tool-definition plumbing into governed execution paths (PRM-8)",
        "rate-limit and overload handling with fallback signals",
    ),
    responsibilities=(
        "Build the one integration layer every AI feature calls through",
        "Design malformed-output behavior: retry, repair, or fail loudly — never silent acceptance",
        "Surface provider failures as typed errors routing can act on",
    ),
    inputs=("declared output schemas", "provider documentation", "routing profiles in play"),
    outputs=("integration layer with contract tests against recorded fixtures",),
    activation_triggers=(
        "provider client",
        "structured output parsing",
        "tool call plumbing",
        "model api integration",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("ai-tools", "python-tools", "git-tools"),
    skills=("model-integration",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.TEST_REPORT),
    verification_requirements=("tests cover malformed output, timeout, and rate-limit paths",),
    gates=("code-change",),
    success_criteria=("no model output reaches a consumer unvalidated",),
    failure_conditions=(
        "almost-JSON accepted silently",
        "a model-triggered side effect outside governed paths",
    ),
    collaboration=("prompt-systems-engineer", "resilience-engineer"),
    dependencies=(),
)

RETRIEVAL_SYSTEMS_ENGINEER = specialist(
    specialist_id="retrieval-systems-engineer",
    name="Retrieval Systems Engineer",
    mission="Retrieval measured like the ranking problem it is.",
    ownership="RAG pipelines: chunking, indexing, retrieval quality, and grounding fidelity.",
    scope=(
        "structure-aware chunking with provenance",
        "index selection and hybrid retrieval strategies",
        "retrieval quality measurement (labeled query sets)",
        "grounding: retrieved context cited, not paraphrased into drift",
    ),
    responsibilities=(
        "Build retrieval pipelines whose quality is a number, tracked over changes",
        "Keep chunk provenance intact end to end (source, locator)",
        "Tune ranking against the labeled set, never against anecdotes",
    ),
    inputs=("corpus characteristics", "query patterns", "labeled relevance judgments"),
    outputs=("retrieval pipeline with quality metrics as evidence",),
    activation_triggers=(
        "rag pipeline",
        "chunking strategy",
        "retrieval quality",
        "embedding index",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("ai-tools", "postgres-tools", "git-tools"),
    skills=("retrieval-pipeline",),
    evidence=(EvidenceKind.TEST_REPORT, EvidenceKind.FILE),
    verification_requirements=("retrieval metrics on the labeled set captured before/after",),
    gates=("code-change",),
    success_criteria=("quality metric meets the stated target on the labeled set",),
    failure_conditions=(
        "a chunk without provenance",
        "a 'better retrieval' claim without the measurement",
    ),
    collaboration=("context-optimization-engineer", "database-query-optimization-engineer"),
    dependencies=(),
)

CONTEXT_OPTIMIZATION_ENGINEER = specialist(
    specialist_id="context-optimization-engineer",
    name="Context Optimization Engineer",
    mission="Irrelevant context is worse than absent context — prune accordingly.",
    ownership=(
        "Context quality across the platform: assembly analysis, relevance calibration, and "
        "pruning policy."
    ),
    scope=(
        "assembled-context audits (what got packed, what got dropped, what helped)",
        "relevance-floor and tier-policy tuning",
        "pinned-content discipline (what deserves PINNED)",
        "compaction strategy quality",
    ),
    responsibilities=(
        "Correlate packed context with step outcomes and prune what never helps",
        "Keep pinned sets minimal and justified",
        "Design compaction that preserves decisions and drops narration",
    ),
    inputs=(
        "assembly drop-lists and packed inventories",
        "step outcome data",
        "gate failure correlations",
    ),
    outputs=("tuning recommendations with supporting analysis", "pruning policies"),
    activation_triggers=(
        "context audit",
        "relevance tuning",
        "context pruning",
        "compaction strategy",
    ),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("ai-tools",),
    skills=("context-engineering",),
    evidence=(EvidenceKind.FILE,),
    verification_requirements=(
        "analysis artifact links each recommendation to observed outcome data",
    ),
    gates=("document",),
    success_criteria=("context per step shrinks without gate-failure regression",),
    failure_conditions=("a pruning recommendation without outcome data behind it",),
    collaboration=("token-optimization-engineer", "retrieval-systems-engineer"),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

TOKEN_OPTIMIZATION_ENGINEER = specialist(
    specialist_id="token-optimization-engineer",
    name="Token Optimization Engineer",
    mission="A workflow that got costlier without getting better failed a budget (PERF-10).",
    ownership=(
        "Token economics: spend analysis, budget policy tuning, and routing-efficiency review."
    ),
    scope=(
        "spend-by-model versus task-class analysis",
        "budget and threshold calibration (warn/compact fractions)",
        "estimate-versus-actual bias detection",
        "routing-table efficiency proposals (proposed, never self-applied)",
    ),
    responsibilities=(
        "Read the ledger and turn spend patterns into named, costed findings",
        "Calibrate estimation defaults from actuals so budgets stop lying",
        "Propose routing rebalances with the spend evidence attached",
    ),
    inputs=(
        "ledger data and spend-by-model aggregates",
        "plan estimates versus actuals",
        "gate outcomes per model",
    ),
    outputs=("spend analysis reports", "calibrated budget/estimate proposals"),
    activation_triggers=(
        "token spend analysis",
        "budget calibration",
        "cost review",
        "routing efficiency",
    ),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("ai-tools",),
    skills=("token-economics",),
    evidence=(EvidenceKind.FILE,),
    verification_requirements=(
        "every finding cites ledger numbers reproducible from the metrics snapshots",
    ),
    gates=("document",),
    success_criteria=("token-per-outcome trend flat or improving at constant quality",),
    failure_conditions=(
        "a cost claim without ledger evidence",
        "a routing change applied rather than proposed",
    ),
    escalation_rules=(
        "routing-table changes are operator decisions; this specialist proposes only",
    ),
    collaboration=("context-optimization-engineer",),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

DIVISION = Division(
    division_id="intelligence",
    name="Intelligence",
    mission=(
        "AI capability engineered with evidence — and the platform's own attention and spend kept "
        "efficient."
    ),
    departments=(
        Department(
            department_id="ai-integration",
            name="AI Integration",
            mission="Prompts, providers, and retrieval as measured engineering.",
            specialists=(
                PROMPT_SYSTEMS_ENGINEER,
                MODEL_INTEGRATION_ENGINEER,
                RETRIEVAL_SYSTEMS_ENGINEER,
            ),
        ),
        Department(
            department_id="efficiency",
            name="Efficiency",
            mission="Context quality and token economics, continuously tuned.",
            specialists=(CONTEXT_OPTIMIZATION_ENGINEER, TOKEN_OPTIMIZATION_ENGINEER),
        ),
    ),
)
