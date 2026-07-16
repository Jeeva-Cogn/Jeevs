"""Quality system — gates that block substandard output.

Public contract: :class:`QualityGate`, :class:`GateRegistry`,
:class:`GateReport`, :class:`Finding`, :class:`Severity`, the
:class:`Criterion` protocol.
See ``docs/subsystems/quality-system.md`` for the full design.
"""

from jeevs.quality.system import (
    Criterion,
    Finding,
    GateRegistry,
    GateReport,
    QualityGate,
    Severity,
)

__all__ = [
    "Criterion",
    "Finding",
    "GateRegistry",
    "GateReport",
    "QualityGate",
    "Severity",
]
