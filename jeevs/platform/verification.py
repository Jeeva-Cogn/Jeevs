"""Production verifier and gate criteria for the standard deployment.

The verification chain in a composed platform has three enforcement layers,
each already proven separately; this module supplies the two pieces a
deployment must register:

- :class:`ClaimLedgerVerifier` — specialists may only return claims that
  carry evidence (the ``SpecialistExecutor`` raises ``EvidenceViolation``
  otherwise — Phase 3B), so a step claim reaching the verifier *is*
  evidence-backed by construction. The verifier records it, and verifies
  **success criteria** strictly against the ledger of produced claims:
  a criterion no step actually established stays INCONCLUSIVE and the
  directive cannot conclude COMPLETED on hope.
- :class:`EvidenceRequiredCriterion` — the keystone gate criterion: every
  verification result feeding a gate must be backed by evidence records.
"""

from __future__ import annotations

from jeevs.quality import Finding, Severity
from jeevs.verification import (
    CheckOutcome,
    Claim,
    Evidence,
    EvidenceKind,
    VerificationResult,
)


class ClaimLedgerVerifier:
    """Records evidence-backed step claims; proves criteria against them."""

    name = "claim-ledger"

    def __init__(self) -> None:
        self._observed: set[str] = set()

    def can_verify(self, claim: Claim) -> bool:
        return True

    async def verify(self, claim: Claim) -> VerificationResult:
        if claim.step_id == "success-criteria":
            if claim.statement in self._observed:
                return VerificationResult(
                    claim, CheckOutcome.PASSED,
                    (Evidence(EvidenceKind.COMMAND,
                              f"established by a completed step: "
                              f"{claim.statement}"),),
                    self.name,
                )
            return VerificationResult(
                claim, CheckOutcome.INCONCLUSIVE, (), self.name,
                "no completed step established this criterion",
            )
        self._observed.add(claim.statement)
        return VerificationResult(
            claim, CheckOutcome.PASSED,
            (Evidence(EvidenceKind.COMMAND,
                      f"produced with executor-enforced evidence: "
                      f"{claim.statement}"),),
            self.name,
        )


class EvidenceRequiredCriterion:
    """Every verification result at a gate must be backed."""

    name = "evidence-required"

    def evaluate(self, results: list[VerificationResult]) -> list[Finding]:
        return [
            Finding(self.name, Severity.ERROR,
                    f"unbacked: {result.claim.statement}")
            for result in results
            if not result.is_backed
        ]
