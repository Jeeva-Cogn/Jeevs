"""Client Engineering division — specialist procedures."""

from __future__ import annotations

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    claim_artifact,
    claim_run,
    deliver,
    input_or_fail,
)


class WebDesignSystemsEngineer(Procedure):
    specialist_id = "web-design-systems-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the design intent, breakpoints, and brand constraints")
        await deliver(
            work, artifact="design-system.css",
            purpose="build-design-system-components",
            inputs={"deliverable": "tokens + primitives + components, themed "
                                   "both ways, zero raw literals"},
        )
        web = work.capability("web-tools")
        claim_run(work, "the design system builds", await web.build())
        claim_artifact(
            work, "every component is token-driven and dual-themed",
            "design-system.css", "token layer with light/dark values per token",
        )


class FrontendStateEngineer(Procedure):
    specialist_id = "frontend-state-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the API contract and screen inventory")
        await deliver(
            work, artifact="state-layer.ts",
            purpose="implement-frontend-data-flow",
            inputs={"deliverable": "typed boundary parsing + four-state async "
                                   "unions + the mutation invalidation map"},
        )
        web = work.capability("web-tools")
        claim_run(work, "type-check and build pass", await web.build())
        claim_run(work, "four-state tests pass per remote interaction",
                  await web.test())


class WebAccessibilityEngineer(Procedure):
    specialist_id = "web-accessibility-engineer"

    async def run(self, work: WorkContext) -> None:
        target = input_or_fail(work, "the changed surfaces and critical journeys")
        web = work.capability("web-tools")
        before = claim_run(
            work, "the pre-remediation scan is captured",
            await web.accessibility_scan(target),
        )
        await deliver(
            work, artifact="remediation.diff",
            purpose="remediate-accessibility-findings",
            inputs={"scan_findings": before.output or before.summary,
                    "deliverable": "fixes per finding: semantics first, "
                                   "ARIA only where semantics fall short"},
        )
        claim_run(work, "the post-remediation scan is clean",
                  await web.accessibility_scan(target))
        work.note("keyboard path walked per journey; notes in remediation.diff")


class FlutterRenderingSpecialist(Procedure):
    specialist_id = "flutter-rendering-specialist"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the janky interaction with its captured trace")
        await deliver(
            work, artifact="widget_restructure.dart",
            purpose="optimize-flutter-rendering",
            inputs={"deliverable": "tree restructure scoped by the trace: "
                                   "extracted const widgets, lazy lists"},
        )
        flutter = work.capability("flutter-tools")
        claim_run(work, "flutter analyze clean", await flutter.analyze())
        claim_run(work, "widget tests pass after the restructure",
                  await flutter.test())
        work.note("before/after trace comparison required at review (PERF-1)")


class FlutterStateArchitectureEngineer(Procedure):
    specialist_id = "flutter-state-architecture-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the screen inventory and the data each consumes")
        await deliver(
            work, artifact="provider_graph.dart",
            purpose="design-riverpod-state-architecture",
            inputs={"deliverable": "layered provider graph + repositories + "
                                   "widget tests covering all four states"},
        )
        flutter = work.capability("flutter-tools")
        claim_run(work, "four-state widget tests pass", await flutter.test())
        claim_run(work, "analyzer clean on the graph", await flutter.analyze())


class FlutterPlatformChannelEngineer(Procedure):
    specialist_id = "flutter-platform-channel-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the native capability and target platform constraints")
        await deliver(
            work, artifact="platform_channel.dart",
            purpose="implement-platform-channel",
            inputs={"deliverable": "typed channel both sides: strict decode, "
                                   "closed error codes, off-main-thread native"},
        )
        flutter = work.capability("flutter-tools")
        claim_run(work, "channel integration tests pass on the target",
                  await flutter.test())


class AndroidPlatformIntegrationEngineer(Procedure):
    specialist_id = "android-platform-integration-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the target matrix and store requirements")
        await deliver(
            work, artifact="build.gradle.kts",
            purpose="configure-android-release",
            inputs={"deliverable": "flavors, env-sourced signing (fails when "
                                   "absent), attributed R8 rules"},
        )
        android = work.capability("android-tools")
        claim_run(work, "the release build succeeds from a clean checkout",
                  await android.gradle("assembleRelease"))
        claim_run(work, "the artifact is release-signed",
                  await android.verify_signing("app-release"))


class AndroidPerformanceEngineer(Procedure):
    specialist_id = "android-performance-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the vitals/profiler data identifying the regression")
        await deliver(
            work, artifact="performance_fix.kt",
            purpose="fix-android-vitals",
            inputs={"deliverable": "the fix attributed by the trace: lazy "
                                   "startup work, leak closure, or batched background work"},
        )
        android = work.capability("android-tools")
        claim_run(work, "the build passes with the fix",
                  await android.gradle("assembleRelease"))
        work.note("before/after profiler runs required at review (PERF-1)")


PROCEDURES: tuple[type[Procedure], ...] = (
    WebDesignSystemsEngineer,
    FrontendStateEngineer,
    WebAccessibilityEngineer,
    FlutterRenderingSpecialist,
    FlutterStateArchitectureEngineer,
    FlutterPlatformChannelEngineer,
    AndroidPlatformIntegrationEngineer,
    AndroidPerformanceEngineer,
)
