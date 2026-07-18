# Contributing to Jeevs

Thanks for your interest in improving Jeevs. This guide describes the
development workflow and the quality bar every change must clear.

> **License note.** Jeevs is proprietary software (see [`LICENSE`](LICENSE)).
> Contributions are accepted under the project's contribution terms; by
> submitting a change you agree it may be incorporated under that license.

## Development setup

```bash
git clone <your-fork>/Jeevs-AI && cd Jeevs-AI
pip install -e '.[api,providers,dev]'
python -m examples.doctor        # verify your environment
```

## The quality bar

Every change must keep the repository green. Before you open a pull request:

```bash
pytest -q                        # all tests pass
ruff check jeevs/ tests/ examples/   # no new lint findings
mypy                             # no new type errors
python -m jeevs.certification    # certification stays GO
```

### Non-negotiable rules

- **Do not modify frozen contracts.** The kernel, subsystems, Prime, the
  organization, the control-plane API/CLI/SDK, and the autonomy layer are
  frozen. The compatibility certification fails CI on any public-symbol
  removal or frozen-surface change.
- **Compose, don't rewrite.** Build on the existing contracts.
- **No fabricated results.** Benchmarks are measured, security claims are
  verified, and limitations are documented — never asserted.
- **Every change is justified** and covered by a test that would fail without
  it.

## Architecture

Start with [`docs/README.md`](docs/README.md) and
[`docs/architecture/repository-structure.md`](docs/architecture/repository-structure.md).
The layering is enforced by `python -m jeevs.certification` (frozen packages
must not import later composing layers, and the import graph must be acyclic).

## Commit and PR conventions

- Write a clear, imperative commit subject and a body explaining *why*.
- Keep each PR focused; a green `pytest`, `ruff`, and `mypy` are required.
- Fill in the pull request template.

## Code of conduct

Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
