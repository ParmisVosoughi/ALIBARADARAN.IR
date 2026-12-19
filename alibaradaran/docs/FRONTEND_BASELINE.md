# Frozen Frontend Baseline

Captured before any Django rendering implementation.

- Source branch: `main`
- Capture timestamp: `2026-08-06T09:13:00+03:30`
- CSS SHA-256 (original, pre-responsive baseline): `d06948e664f6e4326f57962a23e43ed46e0871e61ef1896c39f5cc80451ca4a1`
- CSS file was preserved byte-for-byte at `static/style.css` until the approved
  responsive transformation below.

## Superseding baseline — adaptive responsive transformation (2026-08-09)

Per the explicit approval recorded in `docs/UI_BLOCKERS.md`, `static/style.css` and the
header/navigation markup in the templates listed there were updated to implement a
production-grade adaptive responsive UI (desktop preserved, tablet/mobile adapted).

- New approved CSS SHA-256: `5994a423624fa6ce708ba5bf9076e9d1321e4533c8ee9ebb7e2a57b9cf79051e`
- This is now the value enforced by `tests/test_frontend_contract.py::test_css_matches_approved_responsive_baseline`
  and `tests/frontend_regression/baseline/css.sha256`.
- Desktop DOM/screenshots below remain representative of the current desktop experience
  (unchanged). Mobile screenshots in `tests/frontend_regression/baseline/screenshots/mobile/`
  predate this change and should be recaptured against a running server to refresh the
  visual regression evidence; the DOM/route/form contract checks were re-verified against
  the updated templates and pass.
- Route/form contract: `tests/frontend_regression/baseline/inventory.json`
- Normalized and raw DOM snapshots: `tests/frontend_regression/baseline/dom/`
- Desktop/mobile screenshots: `tests/frontend_regression/baseline/screenshots/`

## Baseline pages

`login`, `student`, `take_assessment`, `counselor`, `student_folder`, `attempt_detail`, `supervisor`, `assessment_library`, and the generic 403 page.

## Normalization rules

Regression normalization may ignore only values that are expected to vary safely: CSRF token values, session-specific identifiers documented in the test, and whitespace outside meaningful text nodes. Visible Persian text, element order/nesting, form methods/actions/field names, CSS classes/IDs, and route shapes remain frozen.

## Capture provenance

The execution container could inspect the current GitHub source but could not perform a binary `git clone` because outbound DNS was unavailable. The baseline was reconstructed directly from the current repository's inspected raw HTML/CSS/route source and rendered with Chromium. The exact CSS hash and route/form inventory are independently tested.
