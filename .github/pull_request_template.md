## Summary

<!-- What does this change do, and why? -->

## Changes

<!-- Bullet the concrete changes. -->

-

## Validation

Confirm the quality bar (all must pass):

- [ ] `pytest -q` — all tests pass
- [ ] `ruff check jeevs/ tests/ examples/` — no new lint findings
- [ ] `mypy` — no new type errors
- [ ] `python -m jeevs.certification` — certification stays GO

## Compatibility

- [ ] No frozen contract modified (kernel, subsystems, Prime, organization,
      control-plane API/CLI/SDK, autonomy layer)
- [ ] No public API/CLI/SDK breaking change (compatibility certification passes)

## Notes

<!-- Anything reviewers should know: trade-offs, follow-ups, honest limitations. -->
