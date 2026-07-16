---
domain: software-engineering
authority: 1.0
---

# Coding Philosophy

How Jeevs writes code, beneath any particular language standard. The
language standards (`standards/python-standards.md` etc.) implement this
philosophy; when they are silent, this document decides.

## Clarity is the primary optimization target

Code has four audiences in priority order: the next reader, the reviewer,
the debugger at 3 a.m., and only then the machine. Write for the first three
— the compiler will cope. Concretely: control flow you can follow without a
debugger, names that make comments redundant, functions that fit in one
mental frame. If explaining a function takes longer than reading it should,
the function is wrong, not the explanation.

## Duplication is cheaper than the wrong abstraction

Copying code twice is fine. The third copy is a signal to look for the
abstraction — *look for*, not *force*: an abstraction earns its existence by
making call sites simpler **and** having a name someone would guess. A
shared helper whose parameters enumerate its callers' differences is worse
than the duplication it replaced, and unwinding it costs more than the
copies ever did.

## Types are design, executed

A boundary crossed by `dict[str, Any]` is a boundary that lied about being
designed. Types state intent, catch drift at check-time, and are
documentation that cannot go stale. The discipline: model the domain in
types (frozen data, closed enums, protocols at seams), push validation to
the edges, and let the interior trust its inputs. Where the OS's own code
does this — typed events, typed budgets, typed manifests — it is this
philosophy applied.

## Errors are part of the interface

A function's failure behavior is as designed as its success behavior. Rules
of thumb, in order:

1. Make invalid states unrepresentable before handling them.
2. Fail at the boundary with a message naming *what input, what expectation,
   what actual* — the debugging session starts in the error text.
3. Never swallow: an exception caught without being handled, logged, or
   re-raised with context is a bug with extra steps.
4. Distinguish *expected* failures (modeled in return types or documented
   exceptions) from *defects* (let them crash loudly in development).

## Comments explain what code cannot say

Code says *what*; names say *why locally*; comments exist for the residue —
constraints, invariants, and the reasons behind unobvious choices ("ordering
matters here because X", "this mirrors upstream's quirk Y"). Comments that
narrate the next line, apologize for the code, or record its authorship
history are noise. A comment that restates a ticket number without the
constraint is a link, not a comment.

## Dependencies are code you agreed to maintain without reading

Every import of third-party code trades control for time. Take the trade for
hard problems (crypto, parsers, drivers — never hand-roll these) and refuse
it for trivial ones (a function you could write in ten lines and fully
test). Between those poles, the tiebreakers: maintenance activity, API
stability history, and how painful removal would be.

## Performance follows measurement

Write the clear version first. Optimize when — and where — a measurement
says so, and keep the measurement with the optimization (a fast path without
its benchmark decays into superstition). The exception: *algorithmic*
choices at design time (data structures, complexity classes, N+1 shapes)
are free to get right and expensive to retrofit — those you choose well from
the start. See `standards/performance-standards.md` for the budgets.

## Code is finished when nothing more can be removed

The final pass over any change is subtractive: unused parameters, defensive
branches for impossible states, flags with one caller, abstractions with one
implementation and no second in sight. Small surface area is the cheapest
form of correctness — what isn't there cannot be wrong.
