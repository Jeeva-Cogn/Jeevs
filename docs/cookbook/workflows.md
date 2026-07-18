# Workflow cookbook

Declarative workflows author a reusable plan in YAML, JSON, or Python and
compile it to an executable plan — deterministically, with no model call at
compile time. Runnable example: [`examples.workflow_definition`](../../examples/workflow_definition.py).

```yaml
name: build-and-ship
description: Build each target, then a gated release.
variables:
  targets: [web, api]
  release: true
steps:
  - id: build
    description: Build a target
    for_each: targets          # unroll one task per element
    loop_var: target
  - id: release
    description: Release the build
    depends_on: [build]        # runs after every build task
    when: release              # condition; skipped if false
    approval: true             # human checkpoint before this task
```

```python
from jeevs.autonomy.workflows import WorkflowDefinition, compile_workflow

definition = WorkflowDefinition.from_yaml(open("workflow.yaml").read())
compiled = await compile_workflow(definition)

print([t.task_id for t in compiled.plan.tasks])   # ['build-0', 'build-1', 'release']
print(compiled.approvals)                          # ('release',)
print(compiled.requires_human_checkpoint)          # True
```

- **`for_each`** unrolls a step into one task per element (`build-0`, `build-1`, …).
- **`depends_on`** maps across unrolled tasks — `release` waits for every build.
- **`when`** is a sandboxed condition (variables only — never code execution).
- **`approval`** marks a task as a human checkpoint.

Conditions are evaluated by the sandboxed evaluator (`safe_eval`): it permits
literals, variable names, comparisons, boolean logic, membership, and
arithmetic — and rejects calls, attribute access, and imports. See
[`docs/subsystems/workflow-engine.md`](../subsystems/workflow-engine.md).
