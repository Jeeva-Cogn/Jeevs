# Design System Construction

## Purpose
Build the web design system once — components, layout primitives, tokens,
theming — so screens compose instead of accreting one-off CSS, and the
visual system stays coherent as features multiply.

## Scope
In: design tokens, component library structure, responsive layout strategy,
light/dark theming, asset discipline (images, bundles).
Out: client state (frontend-data-flow), accessibility auditing
(accessibility-audit — though components are built to pass it), brand
design itself (input, not output).

## Standards
Binding rules: FLT-7's four-state discipline generalized to web components;
NAME-2 one-concept-one-name for token vocabulary
(`knowledge/standards/naming-standards.md`); PERF-5 bounded assets
(`knowledge/standards/performance-standards.md`); Constitution Article X.

## Patterns
- **Tokens before components**: a single source of design values as CSS
  custom properties on `:root`, semantic names over raw values
  (`--color-surface`, `--space-3`, `--radius-control`) — components consume
  tokens, never literals.
- **Dual theming as a system property**: dark values via
  `@media (prefers-color-scheme: dark)` defaults plus explicit
  `[data-theme="dark"]` / `[data-theme="light"]` overrides so a user toggle
  beats the OS setting in both directions. Every token has both values from
  day one.
- **Layout primitives, then components**: a small set of composition
  primitives (stack, cluster, grid, container) built on flex/grid with
  logical properties (`margin-inline`, `padding-block`) — screens compose
  primitives; components never own page layout.
- **Container-driven responsiveness**: components adapt via container
  queries/intrinsic sizing (`minmax()`, `clamp()` type scales) rather than
  page-level breakpoints alone; wide content (tables, code) scrolls inside
  its own `overflow-x: auto` wrapper — the page never scrolls horizontally.
- **Component API discipline**: each component documents its variants,
  states (including empty/error where it renders data), and slots; states
  are props, not consumer CSS overrides.

## Anti-patterns
- Raw hex/px values in component styles — token bypass is how systems rot.
- Single-theme components "to be darkened later" — retrofit costs 10×.
- Breakpoint-per-bug media queries instead of intrinsic layout.
- `!important` escalation wars — specificity structure (layers/naming
  convention) decided once, at system level.
- Images without dimensions/`max-width:100%` — layout shift and overflow.

## Templates
```css
:root {
  --color-surface: #ffffff; --color-ink: #1a1d21;
  --space-1: .25rem; --space-2: .5rem; --space-3: 1rem;
}
@media (prefers-color-scheme: dark) {
  :root { --color-surface: #16181c; --color-ink: #e8eaed; }
}
:root[data-theme="light"] { --color-surface: #ffffff; --color-ink: #1a1d21; }
:root[data-theme="dark"]  { --color-surface: #16181c; --color-ink: #e8eaed; }

.stack { display: flex; flex-direction: column; gap: var(--space-3); }
```
Component checklist entry (per component): variants, states, both themes,
keyboard behavior, usage example — recorded beside the component.

## Checklist
- [ ] Every color/space/size in a token; zero literals in components
- [ ] Both themes render for every component (toggle beats OS setting)
- [ ] No horizontal page scroll at any supported viewport
- [ ] Wide content scrolls in its own container
- [ ] Data-bearing components define loading/empty/error presentation
- [ ] Usage examples exist and render (DOC-8 applied to components)

## Validation
Build passes; rendered captures of representative components in both themes
at narrow/wide viewports attached as FILE evidence; an automated check (or
scripted scan) proves no raw color literals in component styles.

## Review
Judgment checks: can the next screen be built from existing primitives +
components without new CSS files? Do variant APIs stay closed (enum-like)
or is the system leaking a style-override escape hatch? Is the token
vocabulary still one-concept-one-name (NAME-2)?

## Failure modes
- Token sprawl (three names for one gray) → consolidation pass; alias then
  retire, like any deprecation.
- Components forked per feature team → the system lost its review gate;
  changes to the system directory get design-system review.
- Dark theme drift (new components light-only) → the both-themes checklist
  item is gate-level, not advisory.
- Specificity arms race → introduce cascade layers deliberately; never
  patch with `!important`.
