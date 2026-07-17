# CLI Reference

`jeevs` is a local operator tool over an in-process `JeevsPlatform`. It
boots the same composition the control plane serves, runs one command, and
shuts down cleanly. Installed as a console entry point:

```bash
pip install -e ".[api,providers]"
jeevs --help
```

## Global options

| Option | Default | Meaning |
|---|---|---|
| `--state-dir PATH` | `.jeevs` | platform state directory (persistence, vault key, workspace) |
| `--backend NAME` | `sqlite` | persistence backend: `memory`, `file`, or `sqlite` |

Model backing comes from `ANTHROPIC_API_KEY`. Without it, `execute` fails
honestly with a message naming what to configure; every other command works
offline.

## Commands

### `jeevs init`

Initialize the state directory and report what was composed: backend,
workspace path, number of hosted plugins, capability coverage, and whether
a model provider is configured.

```
$ jeevs init
Initialized Jeevs state at .jeevs
  backend:    sqlite
  workspace:  .jeevs/workspace
  plugins:    15 hosted
  coverage:   complete
  model:      not configured (set ANTHROPIC_API_KEY for execution)
```

### `jeevs create <name>`

Create a project. `--description` and `--repository` are optional.

```
$ jeevs create "Invoice API" --repository jeeva-dev06/invoice-api
Created project 'invoice-api'
```

### `jeevs plan <statement>`

Preview the routing for an objective **without executing it**: for each
work item, the resolved task class, quality gate, risk, and token budget.
This is the honest form of "plan" — Prime's pipeline runs a directive to
completion, so `plan` shows what *would* be dispatched rather than pausing
a real run mid-flight.

```
$ jeevs plan "design the API" \
    --step api-contract-architect:"design the contract"
Objective: design the API
Planned steps:
  - step-1: [specialist:api-contract-architect] design the contract
      task_class=deep_reasoning gate=api-endpoint risk=medium budget≈9000
```

### `jeevs execute <statement>`

Submit an objective and wait for its report. Work items are given with
repeatable `--step`, success criteria with repeatable `--criterion`.

Two `--step` forms:

- **Simple**: `specialist:description`
- **Full** (for dependencies/ids): `specialist=…,id=…,desc=…,deps=a;b`

```
$ jeevs execute "design and implement the invoices API" \
    --criterion "route conforms: GET /api/v1/resource -> 200" \
    --step api-contract-architect:"design the invoices api contract" \
    --step specialist=fastapi-runtime-specialist,id=implement,\
desc="implement the routes",deps=step-1
Outcome: completed
Summary: …
  [succeeded] contract
  [succeeded] implement
Spend: 1860 tokens
```

Exit code is `0` on `completed`, `1` on any other outcome or failure.

### `jeevs review <submission_id>`

Print a concluded directive's full report as JSON.

### `jeevs status`

Prime health, backend, submission counts, and any escalations awaiting the
operator.

### `jeevs dashboard`

Print the engineering-intelligence dashboard (markdown).

### `jeevs improve`

Surface analytics-driven improvement candidates — unused skills, gate
rejections, standards cited in failures. **Advisory only**; nothing
changes. This mirrors the intelligence layer's rule: it observes and
advises, never controls.

### `jeevs plugin list`

Every hosted capability plugin with its version, availability, and
reliability verdict.

### `jeevs skill list`

The skill library: id, version, lifecycle status.

### `jeevs workflow list`

Active / recoverable runs — the crash-recovery inventory from the run
store.

### `jeevs update`

States plainly that Jeevs never updates its knowledge or skills
automatically, and points at `jeevs improve` for candidates a human can
apply through review. This is the CLI face of the Phase 3C invariant that
no code writes to `knowledge/` or `skills/`.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | success |
| `1` | command-level failure (directive not completed, unknown submission, not-yet-concluded) |
| `130` | interrupted (Ctrl-C) |
