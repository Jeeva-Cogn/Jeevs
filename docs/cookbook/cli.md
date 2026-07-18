# CLI guide

The `jeevs` command-line interface drives one `JeevsPlatform`. Global options
select the state directory and persistence backend; every subcommand operates
against that state.

```bash
jeevs --state-dir .jeevs --backend sqlite <command>
```

## Commands

| Command | Purpose |
|---|---|
| `jeevs init` | Initialize the state directory. |
| `jeevs create <name> [--description ... --repository ...]` | Create a project. |
| `jeevs plan <statement> [--step ... --criterion ... --project ...]` | Plan an objective. |
| `jeevs execute <statement> [--step ... --criterion ...]` | Plan and execute an objective. |
| `jeevs review <submission_id>` | Show a directive's report. |
| `jeevs status` | Platform status. |
| `jeevs dashboard` | Analytics dashboard. |
| `jeevs improve` / `jeevs update` | Improvement pipeline operations. |
| `jeevs plugin list` | List installed plugins. |
| `jeevs skill list` | List available skills. |
| `jeevs workflow list` | List workflow runs. |

`--step` takes `specialist:description` and is repeatable; `--criterion` adds
a success criterion and is repeatable.

## Example

```bash
jeevs init
jeevs create acme-web --description "Marketing site"
jeevs execute "Add a contact form" \
  --step frontend-engineer:"build the form" \
  --criterion "form validates and submits"
jeevs review <submission_id>
```

Model-backed execution needs `ANTHROPIC_API_KEY` in the environment; planning,
status, and listing work without one.

See [`docs/control-plane/cli-reference.md`](../control-plane/cli-reference.md)
for the full reference.
