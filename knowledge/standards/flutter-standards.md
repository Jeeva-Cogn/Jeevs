---
domain: flutter
authority: 0.9
---

# Flutter Standards

Rules for Flutter applications (covering Android as the primary target,
with iOS/web builds held to the same rules when enabled). Rule ids: `FLT-n`.
The reference quality gate is `mobile-build` (build evidence for the
declared target plus tests for changed modules).

## Project shape

- **FLT-1 — Feature-first structure:** `lib/features/<feature>/` holding
  that feature's UI, state, and data access side by side;
  `lib/core/` only for genuinely cross-feature infrastructure (theme,
  routing, http client, DI wiring). Layer-first trees (`screens/`,
  `models/`, `services/` at top level) scatter every feature across the
  repo and fail review for new projects.
- **FLT-2 — Null safety with no escape hatches:** the `!` operator and
  `late` demand a nearby comment proving the invariant, or a redesign.
  `dynamic` follows the same rule as PY-3's `Any`.
- **FLT-3 — Lints are on and clean:** `flutter_lints` (or stricter) in
  `analysis_options.yaml`, committed (REPO-6), zero analyzer warnings at
  merge. `dart format` is the formatter; no hand-formatting debates.

## State and architecture

- **FLT-4 — One state-management approach per app, chosen by ADR, applied
  everywhere.** House default: **Riverpod** (compile-safe wiring,
  testable without widget tree, scales down to simple cases). Local
  ephemeral UI state (a controller, an animation) stays in
  `StatefulWidget` — lifting it into app state is noise. Mixing paradigms
  ad hoc is the one unforgivable state sin.
- **FLT-5 — Widgets render; they do not decide.** Business rules, IO, and
  navigation decisions live in providers/controllers; a widget with an
  `http` import or branching domain logic fails review. Build methods stay
  small by *extracting widgets* (real classes, `const` where possible —
  they cost nothing and cut rebuilds), not helper methods returning trees.
- **FLT-6 — The data layer is repository-shaped:** UI depends on abstract
  repositories; implementations (REST, cache, secure storage) are injected.
  DTOs parse at the boundary into immutable domain types — JSON maps do not
  travel through the app (the Dart mirror of PY-4).

## Platform and UX obligations

- **FLT-7 — Every async UI state renders all four ways:** loading, data,
  empty, error — designed, not defaulted. An unhandled error state
  (infinite spinner, silent blank) is an ERROR finding (Constitution
  Article X).
- **FLT-8 — Accessibility is in scope from the first screen:** semantic
  labels on interactive elements, touch targets ≥ 48dp, text scales
  without truncating critical UI, contrast per platform guidance.
- **FLT-9 — All user-visible strings go through the localization layer**
  (ARB/`intl`) from day one even for a single-locale app — retrofitting
  l10n is 10× the cost. Dates, numbers, and plurals format by locale,
  never by string concatenation.
- **FLT-10 — Android specifics are engineered, not defaulted:**
  explicit `minSdk` chosen and recorded; release builds signed via
  configs that keep keystores *out of the repo* (Article II); R8/proguard
  rules maintained alongside the deps that need them; build flavors
  (`dev`/`staging`/`prod`) wired to their API endpoints — no runtime "which
  backend" flags in release builds.

## Verification

- **FLT-11 — The test ladder matches the risk:** unit tests for
  providers/repositories (fast, most numerous), widget tests for every
  screen's four states (FLT-7 is checkable — check it), golden tests only
  for deliberately stable visual components, integration tests for the
  critical journeys (login, the money path). `flutter analyze` and
  `flutter test` green are the floor of the `mobile-build` gate;
  the build evidence (`flutter build apk --release` or the target in play)
  is its keystone.
- **FLT-12 — Performance discipline:** `const` constructors wherever legal,
  `ListView.builder`-style lazy construction for unbounded lists, no work
  in `build()` (it runs at 60Hz), images sized/cached deliberately. Jank
  investigations use DevTools traces as evidence (PERF-1) — never "feels
  smoother".
