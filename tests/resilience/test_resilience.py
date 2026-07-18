"""Chaos scenarios must recover for real, and the fault primitives must fault.

These tests run the actual chaos scenarios against the real distributed
runtime and assert genuine recovery — not that a mock returned a tidy value.
They also prove the fault injectors inject real exceptions, because a fault
that never fires would make every resilience claim hollow.
"""

from __future__ import annotations

import json

import pytest

from jeevs.distributed import DistributedQueue
from jeevs.persistence import InMemoryKeyValueStore
from jeevs.resilience import (
    FaultInjectingKeyValueStore,
    HandlerCrash,
    RecoveryMode,
    StorageFault,
    crashing_handler,
    flaky_handler,
    run_chaos,
)
from jeevs.resilience.chaos import (
    scenario_process_restart,
    scenario_scheduler_interruption,
    scenario_storage_fault,
    scenario_worker_crash,
)

# -- the whole chaos suite recovers -----------------------------------------

def test_all_chaos_scenarios_recover() -> None:
    report = run_chaos()
    unrecovered = [o.scenario for o in report.outcomes if not o.recovered]
    assert report.passed, f"unrecovered scenarios: {unrecovered}"
    assert len(report.outcomes) == 6
    # The report is serializable and honest about recovery modes.
    doc = json.loads(report.to_json())
    assert doc["passed"] is True
    assert sum(doc["modes"].values()) == 6


@pytest.mark.parametrize(
    "scenario",
    [scenario_worker_crash, scenario_storage_fault,
     scenario_process_restart, scenario_scheduler_interruption],
)
async def test_individual_scenarios_recover(scenario) -> None:
    outcome = await scenario()
    assert outcome.recovered
    assert outcome.recovery in set(RecoveryMode)
    assert outcome.detail
    assert outcome.evidence


async def test_worker_crash_is_automatic() -> None:
    outcome = await scenario_worker_crash()
    assert outcome.recovery is RecoveryMode.AUTOMATIC
    assert outcome.evidence["final_state"] == "succeeded"


# -- the fault injectors really fault ---------------------------------------

async def test_storage_fault_raises_then_clears() -> None:
    inner = InMemoryKeyValueStore()
    faulty = FaultInjectingKeyValueStore(inner)
    await faulty.put("ns", "k", {"v": 1})       # fine
    faulty.arm(fail_after=0)
    with pytest.raises(StorageFault):
        await faulty.put("ns", "k2", {"v": 2})
    faulty.clear()
    await faulty.put("ns", "k2", {"v": 2})      # recovers
    assert (await faulty.get("ns", "k")) == {"v": 1}


async def test_storage_fault_targets_a_namespace() -> None:
    faulty = FaultInjectingKeyValueStore(InMemoryKeyValueStore())
    faulty.arm(namespace="secrets")
    await faulty.put("public", "k", {"v": 1})   # untargeted ns is fine
    with pytest.raises(StorageFault):
        await faulty.get("secrets", "k")


async def test_flaky_handler_fails_then_succeeds() -> None:
    handler = flaky_handler(2)
    with pytest.raises(HandlerCrash):
        await handler({"n": 1})
    with pytest.raises(HandlerCrash):
        await handler({"n": 1})
    result = await handler({"n": 1})            # third time succeeds
    assert result["ok"] is True


async def test_crashing_handler_always_crashes() -> None:
    handler = crashing_handler()
    for _ in range(3):
        with pytest.raises(HandlerCrash):
            await handler({"n": 1})


async def test_queue_over_faulty_storage_surfaces_the_fault() -> None:
    faulty = FaultInjectingKeyValueStore(InMemoryKeyValueStore())
    queue = DistributedQueue(faulty)
    await queue.enqueue({"n": 1})
    faulty.arm(fail_after=0)
    with pytest.raises(StorageFault):
        await queue.enqueue({"n": 2})           # honest failure, not silent
    faulty.clear()
    assert await queue.depth() == 1             # prior write intact
