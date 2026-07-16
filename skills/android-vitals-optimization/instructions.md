# Android Vitals Optimization

## Purpose
Fix platform-level Android performance — cold start, memory, battery, and
the Play vitals that gate store visibility — with profiler evidence before
and after every change, against stated budgets.

## Scope
In: startup path optimization, memory-leak hunting, background-work and
battery discipline, ANR diagnosis, Play vitals interpretation.
Out: in-framework frame efficiency (flutter-rendering-optimization owns the
widget layer), build configuration (android-release-config).

## Standards
Binding rules: PERF-1/2 — the app cold-start budget is < 2s to first
meaningful frame (`knowledge/standards/performance-standards.md`); FLT-12's
evidence rule (`knowledge/standards/flutter-standards.md`); Article I.

## Patterns
- **Budget, measure, attribute, fix — in that order**: cold start measured
  on the reference (budget) device via macrobenchmark-style timing or
  `adb shell am start -W` (TotalTime) across ≥10 runs, medians reported;
  the trace (Perfetto/System trace) attributes the time before anything is
  "optimized".
- **Startup work is lazy, deferred, or deleted**: everything on the path
  from process start to first meaningful frame justifies itself; SDK
  initializations move to on-first-use or post-first-frame; the Flutter
  engine warm-up interplay is measured, not assumed.
- **Memory leaks hunted with heap dumps, not vibes**: repeat the suspect
  journey N times, dump, look for retained Activities/large bitmaps;
  classic culprits — listeners registered without unregistration,
  singletons holding context, streams never cancelled on the Dart side.
- **ANR discipline**: main thread does no IO, no locks contended with
  background work; ANR traces from Play vitals are read like incident
  evidence — the stack tells you what held the main thread.
- **Battery = background restraint**: scheduled work batched via
  WorkManager with constraints (charging/unmetered where honest), exact
  alarms only for genuinely time-critical features; wakelocks are a
  finding unless argued.
- **Vitals as regression alarms**: crash rate, ANR rate, excessive wakeups
  watched per release (REL-9 staging); a vitals regression is a diagnosed,
  owned defect, not weather.

## Anti-patterns
- Optimizing on a flagship in debug mode — budget device, release/profile
  build, always.
- "Init everything in Application.onCreate" — the anti-startup pattern.
- Fixing memory by `largeHeap=true` — capacity is not a leak fix.
- Polling loops where WorkManager constraints would batch.
- Reading one vitals snapshot as a trend — compare release-over-release.

## Templates
Evidence artifact per fix:
```
metric: cold start, Pixel 4a class device, release build
budget: < 2000ms to first meaningful frame
before: median 3140ms over 12 runs (am start -W)            [runs file]
trace:  1.1s in eager analytics+maps init pre-first-frame    [trace file]
fix:    both SDKs to post-first-frame lazy init; unchanged behavior proven
after:  median 1680ms over 12 runs                           [runs file]
side-effects: first map open +90ms (within its 300ms budget)
```

## Checklist
- [ ] Reference device + release build for every measurement
- [ ] ≥10 runs, medians, both before and after
- [ ] Trace attributes cost before the fix is chosen
- [ ] Startup path inventory: every remaining item justified
- [ ] Leak checks on the changed journeys (repeat-and-dump)
- [ ] Vitals dashboard consulted release-over-release

## Validation
FILE evidence: run tables and traces before/after with the budget stated
and met; COMMAND evidence: the measurement commands themselves; the
mobile-build gate's release build for the exercised configuration.

## Review
Judgment checks: did the deferred work merely move the cost somewhere
user-visible (first-open jank)? Is the leak fixed or the reference merely
shorter-lived? Does the fix survive process death/restore paths?

## Failure modes
- Improvements vanish in production vitals → measured the wrong device
  class or a debug artifact; re-baseline on the budget device.
- Startup regression creep per release → add the startup budget to the
  release checklist (REL-5) so the trend is watched, not rediscovered.
- ANRs from "fast" main-thread IO → there is no fast disk IO on the main
  thread; move it, whatever it is.
- Battery complaints without data → instrument first (battery historian /
  vitals wakeup data); never tune blind.
