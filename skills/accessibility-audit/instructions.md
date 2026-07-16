# Accessibility Audit

## Purpose
Audit and remediate web surfaces so they are usable without perfect
conditions — keyboard-only, screen reader, low vision, high zoom.
Constitution Article X made operational for the web.

## Scope
In: semantic structure, ARIA usage, keyboard operability, focus management,
contrast, text scaling, assistive-technology flows on critical journeys.
Out: building the components (design-system-construction — audited here),
mobile accessibility (FLT-8 territory), legal conformance certification.

## Standards
Binding rules: Constitution Article X
(`knowledge/dna/engineering-constitution.md`); FLT-8's principles applied to
web (`knowledge/standards/flutter-standards.md`); WCAG 2.2 AA as the
external reference bar; REV-4 severity mapping
(`knowledge/standards/review-standards.md`).

## Patterns
- **Semantics first, ARIA second**: native elements (`button`, `nav`,
  `label`+`input`, `dialog`) carry behavior and semantics for free; ARIA
  only where semantics genuinely fall short — the first rule of ARIA is
  don't use ARIA where HTML suffices, and wrong ARIA is worse than none.
- **Keyboard path per journey**: for each critical journey, walk it with
  Tab/Shift-Tab/Enter/Escape/arrows only — every interactive element
  reachable, visible focus at every stop (`:focus-visible` styled in the
  design system), no traps, `Escape` closes what opened.
- **Focus management on dynamic UI**: dialogs trap-and-restore focus
  (native `<dialog>`/`showModal` gives most of it); route changes move
  focus to the new main heading; async results announce via a polite live
  region.
- **Contrast and scaling by construction**: token pairs checked ≥4.5:1
  (normal text) / 3:1 (large, UI components) in *both themes*; layout
  survives 200% zoom and text-only scaling without truncating controls.
- **Names for everything interactive**: accessible name from visible text
  where possible; icon-only controls get `aria-label`; form fields get
  real `<label>`s, errors linked via `aria-describedby`.

## Anti-patterns
- `div onclick` interactive elements — no role, no keyboard, no focus.
- `outline: none` without a replacement focus style.
- Placeholder-as-label; disappearing context once typing starts.
- `aria-hidden` on focusable content, or redundant roles restating
  semantics (`role="button"` on `<button>`).
- Color as the only signal (error = red border only).
- Auto-focus stealing and scroll-jacking on load.

## Templates
Audit record per surface:
```
surface: invoice list + detail (changed in PR #N)
scan: axe-core via @axe-core/playwright — 0 violations (was 7)  [report file]
keyboard: list -> filter -> open detail -> void action -> confirm dialog
  all reachable; focus visible; Escape restores to trigger        [notes]
screen reader: NVDA pass on the journey; announcements sensible   [notes]
contrast: tokens pass AA both themes                               [check output]
zoom 200%: no loss of controls or content                          [capture]
findings fixed: 5 ERROR (unlabeled icon buttons, focus trap), 2 WARNING
```

## Checklist
- [ ] Automated scan clean (or findings dispositioned) on changed surfaces
- [ ] Keyboard-only walk of each critical journey recorded
- [ ] Focus visible everywhere; trapped and restored around modals
- [ ] Accessible names on all interactive elements; labels on all fields
- [ ] Contrast pairs pass in both themes; 200% zoom survives
- [ ] Live regions announce async outcomes on audited flows

## Validation
COMMAND evidence: automated scan output (before/after counts) captured;
FILE evidence: the audit record above with keyboard-path notes. Fixes land
with regression checks where tooling can hold them (scan in CI on the
component library).

## Review
Judgment checks beyond scanners (scanners catch ~a third): does the reading
order match the visual order? Do announcements make sense *in sequence* on
a real journey? Is anything conveyed only by hover? Would you complete the
money path with the screen off?

## Failure modes
- Scan-clean but unusable — automated tools can't judge flows; the
  keyboard/reader walk is the real audit, the scan is the floor.
- Regressions from new components → accessibility checks belong in the
  design-system component checklist, not just page audits.
- ARIA added to silence the scanner → wrong ARIA ships broken semantics
  with a green badge; fix the element choice instead.
- Focus lost after async replace → manage focus at the mutation site; the
  live-region pattern covers announcements, not focus.
