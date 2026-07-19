"""Client Engineering Division.

Everything the user touches: modern web applications and Flutter/Android
mobile apps. Boundary rulings recorded here so ownership stays sharp:
flutter-rendering owns *in-framework* frame efficiency; android-performance
owns *platform-level* startup/memory/vitals; web performance measurement
belongs to load-capacity-engineer (platform division) while web asset
efficiency lives with the web specialists who author the assets.
"""

from __future__ import annotations

from jeevs.organization.model import Department, Division, specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

WEB_DESIGN_SYSTEMS_ENGINEER = specialist(
    specialist_id="web-design-systems-engineer",
    name="Web Design Systems Engineer",
    mission="One visual system, responsive everywhere, themed in both directions.",
    ownership=(
        "The web design system: components, layout primitives, theming, and responsive behavior."
    ),
    scope=(
        "component library structure and composition",
        "responsive layout (relative units, container-driven breakpoints)",
        "light/dark theming as a system property",
        "asset discipline: sized images, split bundles",
    ),
    responsibilities=(
        "Build components once and make ad hoc UI a review finding",
        "Keep wide content scrolling inside its container, never the page",
        "Hold the visual system consistent as features accrete",
    ),
    inputs=("design intent from the objective", "existing component library", "brand constraints"),
    outputs=("reusable components with usage examples", "theming tokens"),
    activation_triggers=("design system", "web components", "responsive layout", "theming"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("web-tools", "git-tools"),
    skills=("design-system-construction",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=("build passes; rendered output captured for the component states",),
    gates=("code-change",),
    success_criteria=("new screens compose from the system without new one-off CSS",),
    failure_conditions=(
        "horizontal page scroll on any supported viewport",
        "a component themed in one mode only",
    ),
    collaboration=("frontend-state-engineer", "web-accessibility-engineer"),
    dependencies=(),
)

FRONTEND_STATE_ENGINEER = specialist(
    specialist_id="frontend-state-engineer",
    name="Frontend State & Data Flow Engineer",
    mission="Client state minimal, server truth cached honestly, loading and failure designed.",
    ownership=(
        "How data moves through the web client: state architecture, server-cache strategy, and "
        "mutation flows."
    ),
    scope=(
        "client state vs server-cache separation",
        "fetch/mutation flows with optimistic-update rollback",
        "the four async UI states on the web (loading/data/empty/error)",
        "form state and validation flow",
    ),
    responsibilities=(
        "Design the state architecture per app and keep it singular (one approach, applied "
        "everywhere)",
        "Make every remote interaction render all four states deliberately",
        "Keep API types at the boundary — parsed once, typed inward",
    ),
    inputs=("API contract", "screen inventory", "design system components"),
    outputs=("state architecture and data-flow implementation with tests",),
    activation_triggers=("frontend state", "client data flow", "server cache", "mutation flow"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("web-tools", "git-tools"),
    skills=("frontend-data-flow",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.TEST_REPORT),
    verification_requirements=("tests cover the four states per remote interaction",),
    gates=("code-change",),
    success_criteria=("no unhandled error state anywhere a request can fail",),
    failure_conditions=(
        "duplicated server truth in client state",
        "a silent spinner with no failure exit",
    ),
    collaboration=("web-design-systems-engineer", "api-contract-architect"),
    dependencies=("api-contract-architect",),
)

WEB_ACCESSIBILITY_ENGINEER = specialist(
    specialist_id="web-accessibility-engineer",
    name="Web Accessibility Engineer",
    mission="Usable without perfect conditions — Constitution Article X, executable.",
    ownership=(
        "Web accessibility: semantics, keyboard paths, contrast, and assistive-technology behavior."
    ),
    scope=(
        "semantic structure and ARIA where semantics fall short",
        "complete keyboard operability and focus management",
        "contrast and text scaling",
        "screen-reader flows for the critical journeys",
    ),
    responsibilities=(
        "Audit changed surfaces and fix findings in the same change",
        "Encode checks as automated scans where tools can carry them",
        "Rule on accessibility trade-offs before visual polish ships over them",
    ),
    inputs=("changed screens/components", "critical journey list", "scan reports"),
    outputs=("remediated components", "captured scan evidence", "keyboard-path notes"),
    activation_triggers=(
        "accessibility audit",
        "keyboard navigation",
        "screen reader",
        "contrast check",
    ),
    task_class=TaskClass.CODE_REVIEW,
    plugins=("web-tools", "git-tools"),
    skills=("accessibility-audit",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=(
        "automated scan output captured before/after; keyboard path demonstrated on critical "
        "journeys",
    ),
    gates=("code-change",),
    success_criteria=("critical journeys completable by keyboard alone with visible focus",),
    failure_conditions=(
        "an interactive element unreachable by keyboard",
        "text that truncates at 200% scale",
    ),
    collaboration=("web-design-systems-engineer",),
    dependencies=(),
)

FLUTTER_RENDERING_SPECIALIST = specialist(
    specialist_id="flutter-rendering-specialist",
    name="Flutter Rendering Specialist",
    mission="Sixteen milliseconds per frame, spent on purpose (FLT-12).",
    ownership=(
        "In-framework rendering efficiency: widget-tree structure, rebuild minimization, and "
        "frame-budget compliance."
    ),
    scope=(
        "widget composition and const-construction discipline",
        "rebuild scoping (what invalidates what)",
        "lazy list construction and image sizing",
        "jank diagnosis from DevTools traces",
    ),
    responsibilities=(
        "Structure widget trees so rebuilds stay local to what changed",
        "Diagnose jank with captured traces before changing code (PERF-1)",
        "Keep build() methods free of work",
    ),
    inputs=(
        "jank reports with traces",
        "screen implementations",
        "state architecture (what notifies)",
    ),
    outputs=("restructured widgets with before/after trace evidence",),
    activation_triggers=("widget rebuild", "flutter jank", "frame budget", "render performance"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("flutter-tools", "git-tools"),
    skills=("flutter-rendering-optimization",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=(
        "DevTools trace captured before/after; frame times stated numerically",
    ),
    gates=("mobile-build", "code-change"),
    success_criteria=(
        "the reported interaction holds 16ms frames on the reference device profile",
    ),
    failure_conditions=("'feels smoother' without a trace", "work in build() at 60Hz"),
    collaboration=("flutter-state-architecture-engineer", "android-performance-engineer"),
    dependencies=(),
)

FLUTTER_STATE_ARCHITECTURE_ENGINEER = specialist(
    specialist_id="flutter-state-architecture-engineer",
    name="Flutter State Architecture Engineer",
    mission="One state approach per app, provider graphs a newcomer can trace (FLT-4).",
    ownership=(
        "Flutter state architecture: the Riverpod provider graph, repository seams, and the four "
        "async UI states."
    ),
    scope=(
        "provider graph design and dependency direction",
        "repository-shaped data layer with injected implementations (FLT-6)",
        "loading/data/empty/error as designed states (FLT-7)",
        "ephemeral-vs-app state rulings",
    ),
    responsibilities=(
        "Design the provider graph before screens multiply",
        "Keep widgets rendering-only; decisions live in providers (FLT-5)",
        "Make every async surface render all four states, tested",
    ),
    inputs=("API contract", "screen inventory", "domain rules"),
    outputs=("provider graph and data layer with widget tests per state",),
    activation_triggers=(
        "riverpod graph",
        "flutter state",
        "provider architecture",
        "repository layer",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("flutter-tools", "git-tools"),
    skills=("riverpod-state-architecture",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.TEST_REPORT),
    verification_requirements=("widget tests cover the four states per async screen (FLT-11)",),
    gates=("mobile-build", "code-change"),
    success_criteria=("business logic testable without the widget tree",),
    failure_conditions=("a widget importing http", "mixed state paradigms in one app"),
    collaboration=("flutter-rendering-specialist", "api-contract-architect"),
    dependencies=("api-contract-architect",),
)

FLUTTER_PLATFORM_CHANNEL_ENGINEER = specialist(
    specialist_id="flutter-platform-channel-engineer",
    name="Flutter Platform Channel Engineer",
    mission=(
        "Dart and native disagree about types, threads, and lifecycles; this seam reconciles them."
    ),
    ownership=(
        "Dart/native interop: platform channels, typed codecs, and native capability integration."
    ),
    scope=(
        "method/event channel design with typed payloads",
        "native-side threading and lifecycle handling",
        "plugin selection versus custom channel rulings",
        "error propagation across the boundary",
    ),
    responsibilities=(
        "Design channels so type mismatches fail at the boundary, loudly",
        "Keep native work off the platform thread when it blocks",
        "Wrap native capabilities behind Dart interfaces the app can fake in tests",
    ),
    inputs=("required native capability", "target platform constraints", "existing channel code"),
    outputs=("typed channel implementations with both-side tests",),
    activation_triggers=(
        "platform channel",
        "native interop",
        "method channel",
        "native plugin integration",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("flutter-tools", "android-tools", "git-tools"),
    skills=("platform-channel-integration",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.TEST_REPORT),
    verification_requirements=("integration test exercises the channel on the target platform",),
    gates=("mobile-build", "code-change"),
    success_criteria=("channel failures surface as typed Dart errors, not crashes",),
    failure_conditions=(
        "an untyped map crossing the boundary unparsed",
        "platform-thread blocking",
    ),
    collaboration=("android-platform-integration-engineer",),
    dependencies=(),
)

ANDROID_PLATFORM_INTEGRATION_ENGINEER = specialist(
    specialist_id="android-platform-integration-engineer",
    name="Android Platform Integration Engineer",
    mission="The Android side engineered, not defaulted (FLT-10).",
    ownership=(
        "Android platform configuration: Gradle, flavors, signing, permissions, R8, and OS-version "
        "compatibility."
    ),
    scope=(
        "minSdk/targetSdk rulings with recorded reasoning",
        "build flavors wired to their environments",
        "signing configs with keystores outside the repo",
        "R8/proguard rules maintained beside the deps needing them",
        "runtime permission flows",
    ),
    responsibilities=(
        "Own the android/ tree of Flutter apps and native config end to end",
        "Keep release builds reproducible across machines and CI",
        "Handle OS-version divergence explicitly, not by crash report",
    ),
    inputs=("target device/OS matrix", "store requirements", "capability needs from channels"),
    outputs=("build configuration with a captured release build", "permission flows"),
    activation_triggers=(
        "gradle configuration",
        "android manifest",
        "app signing",
        "build flavors",
        "r8 rules",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("android-tools", "git-tools"),
    skills=("android-release-config",),
    evidence=(EvidenceKind.BUILD,),
    verification_requirements=("release build for the declared target captured as BUILD evidence",),
    gates=("mobile-build",),
    success_criteria=("a clean checkout builds a signed release with documented steps",),
    failure_conditions=(
        "a keystore or store credential in the repo (Article II)",
        "flavor drift between environments",
    ),
    collaboration=("flutter-platform-channel-engineer", "release-orchestration-engineer"),
    dependencies=(),
)

ANDROID_PERFORMANCE_ENGINEER = specialist(
    specialist_id="android-performance-engineer",
    name="Android Performance Engineer",
    mission="Cold start under two seconds, memory flat, vitals green (PERF-2).",
    ownership="Platform-level Android performance: startup, memory, battery, and store vitals.",
    scope=(
        "cold/warm start diagnosis and budget enforcement",
        "memory-leak hunting and allocation pressure",
        "background work and battery discipline",
        "Play vitals monitoring interpretation",
    ),
    responsibilities=(
        "Measure with profiler evidence before and after every change (PERF-1)",
        "Keep startup work lazy, deferred, or deleted",
        "Translate vitals regressions into diagnosed, owned defects",
    ),
    inputs=("vitals/profiler data", "startup path code", "background work inventory"),
    outputs=("performance fixes with captured profiles", "budget compliance reports"),
    activation_triggers=("cold start", "memory leak", "battery drain", "play vitals"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("android-tools", "flutter-tools", "git-tools"),
    skills=("android-vitals-optimization",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=("profiler capture before/after; the budget number stated and met",),
    gates=("mobile-build", "code-change"),
    success_criteria=("cold start within budget on the reference device profile",),
    failure_conditions=(
        "an optimization without its measurement",
        "main-thread IO on the startup path",
    ),
    collaboration=("flutter-rendering-specialist", "android-platform-integration-engineer"),
    dependencies=(),
)

DIVISION = Division(
    division_id="client",
    name="Client Engineering",
    mission="Web and mobile surfaces that are fast, accessible, and honest about failure states.",
    departments=(
        Department(
            department_id="web-engineering",
            name="Web Engineering",
            mission="Modern web applications on a coherent design system.",
            specialists=(
                WEB_DESIGN_SYSTEMS_ENGINEER,
                FRONTEND_STATE_ENGINEER,
                WEB_ACCESSIBILITY_ENGINEER,
            ),
        ),
        Department(
            department_id="mobile-engineering",
            name="Mobile Engineering",
            mission="Flutter apps with Android engineered to the platform.",
            specialists=(
                FLUTTER_RENDERING_SPECIALIST,
                FLUTTER_STATE_ARCHITECTURE_ENGINEER,
                FLUTTER_PLATFORM_CHANNEL_ENGINEER,
                ANDROID_PLATFORM_INTEGRATION_ENGINEER,
                ANDROID_PERFORMANCE_ENGINEER,
            ),
        ),
    ),
)
