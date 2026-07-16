# Flutter Rendering Optimization

## Purpose
Hold the 16ms frame budget by structuring widget trees so rebuilds stay
local, lists build lazily, and every jank claim is diagnosed and proven
with captured DevTools traces.

## Scope
In: widget composition, rebuild scoping, const discipline, lazy lists,
image sizing, repaint boundaries, trace-driven jank diagnosis.
Out: state architecture (riverpod-state-architecture — decides *what*
notifies), platform-level performance (android-vitals-optimization owns
startup/memory/battery).

## Standards
Binding rules: FLT-5/12 (`knowledge/standards/flutter-standards.md`);
PERF-1/2 measurement discipline
(`knowledge/standards/performance-standards.md`); Article I — no
"feels smoother" (`knowledge/dna/engineering-constitution.md`).

## Patterns
- **Trace first**: reproduce the jank in profile mode on a real device,
  capture the DevTools performance timeline, identify whether the cost is
  build, layout, paint, or raster — each has different fixes; guessing
  fixes the wrong one.
- **Scope rebuilds to what changed**: extract subtrees into real widget
  classes (not helper methods — classes get their own element and can
  short-circuit); consume state as narrowly as the state layer allows
  (`select`-style granular watching) so a field change rebuilds a leaf,
  not a screen.
- **`const` aggressively**: const constructors skip rebuild entirely;
  enable the lints (`prefer_const_constructors` family) and treat
  violations as findings.
- **Lazy everything unbounded**: `ListView.builder`/`SliverList` with
  `itemExtent`/`prototypeItem` when heights are uniform (kills per-item
  layout cost); never `ListView(children: [...])` for data-driven lists.
- **RepaintBoundary around independently-animating regions**: isolates
  raster work (progress indicators, animated headers over static lists);
  verify with the repaint-rainbow debug flag rather than sprinkling
  boundaries blindly — each costs a layer.
- **Images sized at decode**: `cacheWidth`/`cacheHeight` (or properly sized
  assets) so a 4000px photo never decodes to fill a 200px box.

## Anti-patterns
- Work in `build()` — parsing, sorting, formatting at 60Hz (FLT-12); build
  methods read prepared state.
- Helper methods returning widget trees where a class should exist —
  no element boundary, no rebuild short-circuit, no const.
- `setState` at the screen root for leaf-level changes.
- `Opacity`/`ClipRRect` wrapping animated children where
  `AnimatedOpacity`/`DecoratedBox` variants avoid saveLayer costs.
- Shrink-wrapped nested scrollables forcing full layout of lazy lists.

## Templates
Evidence artifact per jank fix:
```
interaction: invoice list scroll @ 120 items (Pixel 6a, profile mode)
before: avg build 11.2ms, raster 9.8ms, 23% frames > 16ms   [trace file]
cause: per-row DateFormat + unconstrained image decode (timeline: build)
fix: precomputed display fields in provider; cacheWidth on thumbnails;
     row extracted to const-capable InvoiceTile
after: avg build 2.1ms, raster 4.3ms, 0 frames > 16ms        [trace file]
```

## Checklist
- [ ] Trace captured before any change; cost attributed (build/layout/paint/raster)
- [ ] Rebuild scope verified (rebuild counts or debug flags), not assumed
- [ ] const lints clean on touched files
- [ ] Unbounded lists built lazily with extent hints where uniform
- [ ] Images decode at display size
- [ ] After-trace proves the budget on the reference device profile

## Validation
FILE evidence: before/after traces with frame stats stated numerically
against the 16ms budget; COMMAND evidence: `flutter analyze` clean and the
`mobile-build` gate's build for the target.

## Review
Judgment checks: is the fix structural (tree shape) or a patch (memo one
value)? What re-janks at 10× items? Did rebuild scoping follow the state
graph or fight it (if fighting — route to riverpod-state-architecture)?

## Failure modes
- Optimized in debug mode → debug numbers are fiction; profile mode on
  device, always.
- Jank returns with the next feature → the expensive pattern (work in
  build) wasn't named in review; add the lint/finding, not another patch.
- RepaintBoundary sprinkled everywhere → layer explosion raises raster
  cost; boundaries are placed by trace evidence.
- Smooth on flagship, janky on budget devices → reference device profile is
  part of the budget (PERF-2); test where the users are.
