# Defining and Publishing a New Assessment

1. Obtain an approved source document and record its exact pages.
2. Compare parsed text with rendered page images. Never infer missing items, options, order, scores, reverse keys, subscales, norms, thresholds, or interpretation text.
3. Add a structured definition to the catalog with a unique code, exact item count/text, options and integer scores, explicit direct/reverse items, exact subscale mappings, source rules, interpretation bands, and source pages.
4. Keep `scoringEnabled=false` and `publicationEligible=false` whenever any source ambiguity remains.
5. Run the pure scoring and Watcher tests, including minimum/maximum/boundary/golden cases.
6. Import the catalog. The importer is idempotent and refuses to mutate a published definition whose hash changes.
7. A Psychometric Approver must create the matching approval record for the assessment and scoring hashes. Only then does `TestVersion.assignable` become true.
8. To change a published definition, create a new version. Never edit the historical version. Existing attempts use their immutable execution/scoring snapshot.

Required evidence: source page references, definition hash, scoring hash, approver/role, decision, description, date, and Watcher findings.

## Visual entry workflow

For a draft instrument, technical administrators and psychometric approvers may use `/assessment-library/new` and the version builder page instead of preparing JSON manually. The visual builder writes the same normalized models and rebuilds `definition_json`, `definition_hash`, and `scoring_hash` after each accepted change.

The visual builder intentionally supports only the deterministic engine features currently implemented: one shared option set, integer option scores, direct/reverse items, summed subscales, optional summed total, source rules, and total-score interpretation bands. It cannot directly publish an assessment and cannot edit a verified, published, or retired version.
