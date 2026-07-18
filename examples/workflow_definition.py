"""Declarative workflows: author in YAML, compile to an executable plan.

Shows conditions (``when``), loops (``for_each``), dependencies, and an
approval checkpoint — all compiled deterministically, with no model call.

    python -m examples.workflow_definition
"""

from __future__ import annotations

from typing import Any

_YAML = """
name: build-and-ship
description: Build each target, then a gated release.
variables:
  targets: [web, api]
  release: true
steps:
  - id: build
    description: Build a target
    for_each: targets
    loop_var: target
  - id: release
    description: Release the build
    depends_on: [build]
    when: release
    approval: true
"""


async def main() -> dict[str, Any]:
    from jeevs.autonomy.workflows import WorkflowDefinition, compile_workflow

    definition = WorkflowDefinition.from_yaml(_YAML)
    compiled = await compile_workflow(definition)

    task_ids = [t.task_id for t in compiled.plan.tasks]
    result = {
        "name": compiled.name,
        "tasks": task_ids,
        "approvals": list(compiled.approvals),
        "requires_checkpoint": compiled.requires_human_checkpoint,
    }
    print(f"compiled {compiled.name}: {len(task_ids)} tasks "
          f"({task_ids}); approvals={result['approvals']}")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
