"""Resilience certification — chaos testing with honest recovery reporting.

Resilience is only real if the failure is real. :mod:`.faults` injects genuine
faults into the frozen contracts (storage that raises, handlers that crash);
:mod:`.chaos` runs the actual runtime against those faults and records how it
recovered — ``automatic``, ``manual`` (with the failure surfaced, not
swallowed), or ``none`` (a documented limitation). No recovery is ever
claimed that did not happen.

    python -m jeevs.resilience -o resilience/
"""

from jeevs.resilience.chaos import (
    ChaosReport,
    RecoveryMode,
    ScenarioOutcome,
    run_chaos,
    run_chaos_async,
)
from jeevs.resilience.faults import (
    FaultInjectingKeyValueStore,
    HandlerCrash,
    ProviderFault,
    StorageFault,
    crashing_handler,
    flaky_handler,
)

__all__ = [
    "ChaosReport",
    "FaultInjectingKeyValueStore",
    "HandlerCrash",
    "ProviderFault",
    "RecoveryMode",
    "ScenarioOutcome",
    "StorageFault",
    "crashing_handler",
    "flaky_handler",
    "run_chaos",
    "run_chaos_async",
]
