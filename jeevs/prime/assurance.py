"""Prime's assurance coordinators: verification and quality.

Verification turns claims into evidence-backed facts; quality applies the
gates. Prime *coordinates* both and ignores neither — a verification failure
or a failed gate is always acted on (retry with the findings, or fail
honestly), never talked past. This module is where "Prime must never ignore
verification failures" is implemented rather than promised.
"""

from __future__ import annotations

from jeevs.config import JeevsConfig
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.metrics import CoreMetrics, MetricsRegistry
from jeevs.prime.state import Directive
from jeevs.quality import GateRegistry, GateReport, Severity
from jeevs.verification import (
    CheckOutcome,
    Claim,
    VerificationResult,
    VerifierRegistry,
)

_SEVERITY_BY_NAME = {
    "info": Severity.INFO,
    "warning": Severity.WARNING,
    "error": Severity.ERROR,
    "critical": Severity.CRITICAL,
}


def blocking_severity_from_config(config: JeevsConfig) -> Severity:
    try:
        return _SEVERITY_BY_NAME[config.quality.blocking_severity.lower()]
    except KeyError as exc:
        raise ValueError(
            f"unknown quality.blocking_severity {config.quality.blocking_severity!r}; "
            f"expected one of {sorted(_SEVERITY_BY_NAME)}"
        ) from exc


class VerificationCoordinator:
    """Dispatches claims to the verifier registry and applies the

    evidence-acceptance policy from configuration."""

    def __init__(self, verifiers: VerifierRegistry, bus: EventBus,
                 metrics: MetricsRegistry, require_evidence: bool) -> None:
        self._verifiers = verifiers
        self._bus = bus
        self._metrics = metrics
        self.require_evidence = require_evidence

    def accepted(self, result: VerificationResult) -> bool:
        """The single acceptance rule. With evidence required (default):

        only an evidence-backed PASS counts. Relaxed: INCONCLUSIVE is
        tolerated, an explicit FAIL never is."""
        if self.require_evidence:
            return result.is_backed
        return result.outcome is not CheckOutcome.FAILED

    async def verify_claims(
        self, directive: Directive, run_id: str, step_id: str, claims: list[str]
    ) -> list[VerificationResult]:
        results: list[VerificationResult] = []
        for statement in claims:
            claim = Claim(statement=statement, step_id=step_id, run_id=run_id)
            result = await self._verifiers.verify(claim)
            results.append(result)
            passed = self.accepted(result)
            if not passed:
                self._metrics.count(CoreMetrics.VERIFICATION_FAILURES_TOTAL)
            await self._bus.publish(Event(
                CoreEvents.VERIFICATION_PASSED if passed else CoreEvents.VERIFICATION_FAILED,
                EventCategory.QUALITY,
                {"step_id": step_id, "claim": statement,
                 "outcome": result.outcome.value, "verifier": result.verifier},
                source="prime", correlation_id=directive.directive_id,
            ))
        return results

    async def criteria_results(
        self, directive: Directive
    ) -> list[VerificationResult]:
        """Verify every success criterion of the directive as a claim."""
        run_id = directive.run_id or directive.directive_id
        return await self.verify_claims(
            directive, run_id, "success-criteria",
            list(directive.objective.success_criteria),
        )

    def all_satisfied(self, results: list[VerificationResult]) -> bool:
        return bool(results) and all(self.accepted(r) for r in results)


class QualityCoordinator:
    """Resolves and evaluates step gates over verification results."""

    def __init__(self, gates: GateRegistry, bus: EventBus,
                 metrics: MetricsRegistry, blocking_severity: Severity) -> None:
        self._gates = gates
        self._bus = bus
        self._metrics = metrics
        self.blocking_severity = blocking_severity

    async def evaluate_step(
        self, directive: Directive, step_id: str, gate_name: str | None,
        results: list[VerificationResult],
    ) -> GateReport | None:
        """Evaluate the step's gate, if it declared one. Returns the report;

        the orchestrator owns what a failure does to the attempt."""
        if gate_name is None:
            return None
        gate = self._gates.get(gate_name)  # existence was proven at planning
        report = gate.evaluate(results, blocking_severity=self.blocking_severity)
        if not report.passed:
            self._metrics.count(
                CoreMetrics.GATE_FAILURES_TOTAL, labels={"gate": gate_name}
            )
        await self._bus.publish(Event(
            CoreEvents.GATE_PASSED if report.passed else CoreEvents.GATE_FAILED,
            EventCategory.QUALITY,
            {"step_id": step_id, "gate": gate_name,
             "blocking_findings": len(report.blocking_findings)},
            source="prime", correlation_id=directive.directive_id,
        ))
        return report

    @staticmethod
    def failure_summary(report: GateReport) -> str:
        findings = "; ".join(
            f"[{f.severity.name}] {f.criterion}: {f.message}"
            for f in report.blocking_findings
        )
        return f"gate {report.gate!r} blocked: {findings}"
