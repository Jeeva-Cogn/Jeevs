"""Verification system — evidence-based claim checking.

Public contract: :class:`Claim`, :class:`Evidence`,
:class:`VerificationResult`, :class:`CheckOutcome`, the :class:`Verifier`
protocol, and :class:`VerifierRegistry`.
See ``docs/subsystems/verification-system.md`` for the full design.
"""

from jeevs.verification.system import (
    CheckOutcome,
    Claim,
    Evidence,
    EvidenceKind,
    VerificationResult,
    Verifier,
    VerifierRegistry,
)

__all__ = [
    "CheckOutcome",
    "Claim",
    "Evidence",
    "EvidenceKind",
    "VerificationResult",
    "Verifier",
    "VerifierRegistry",
]
