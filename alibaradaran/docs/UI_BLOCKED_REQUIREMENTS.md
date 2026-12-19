# UI Blockers

## Approved deviation — 2026-08-09: adaptive responsive transformation

The frontend freeze established in `PROMPT_DJANGO_BACKEND_FRONTEND_FROZEN.md` allowed
changes to `static/style.css` and the frozen appearance **with explicit written user
approval**. That approval was given directly by the product owner in-session, requesting
a full production-grade responsive/adaptive transformation (mobile, tablet, desktop),
per the accompanying master prompt.

Scope of the approved deviation:

- `static/style.css` is no longer byte-frozen to the original hash; it is now frozen to a
  **new approved baseline hash** recorded in `tests/frontend_regression/baseline/css.sha256`
  and asserted by `tests/test_frontend_contract.py::test_css_matches_approved_responsive_baseline`.
- Desktop (>900px) visual layout, spacing, colors, typography, and DOM structure are
  **unchanged** — only additive, non-visible-on-desktop markup was introduced (a hidden
  checkbox + label used for a CSS-only mobile navigation drawer; `display:none` on
  desktop).
- Tablet and mobile breakpoints (<=900px, <=620px, <=420px) were reworked to be
  adaptive rather than shrunk: the top navigation collapses into an off-canvas drawer
  toggled by a checkbox/label pattern (no JavaScript, no external assets — the existing
  `test_frozen_ui_has_no_javascript_or_external_asset_dependency` guard remains
  enforced and passing), grids reflow instead of forcing multi-column layouts into
  narrow viewports, touch targets are enlarged to >=44px, and safe-area insets are
  respected for the sticky assessment action bar.
- No routes, form actions, field names, visible Persian text, business logic, scoring,
  authentication, or authorization behavior were changed. `test_template_forms_keep_legacy_actions_and_fields`,
  `test_visible_baseline_text_is_retained`, and the RBAC/scoring test suites remain the
  source of truth and were left untouched.

Any *further* visual/DOM deviation beyond this approved responsive baseline must still be
recorded here and reflected in a new baseline hash before implementation.
