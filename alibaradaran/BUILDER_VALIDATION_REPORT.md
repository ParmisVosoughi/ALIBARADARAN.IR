# Assessment Builder Validation Report

## Implemented

- Protected Persian page for creating a new draft assessment/version.
- Protected Persian page for entering response options, questions, reverse scoring, subscales, source rules, interpretation bands, and total-score settings.
- Automatic rebuild of normalized `definition_json`, assessment hash, and scoring hash after accepted changes.
- Draft-only editing; verified, published, and retired versions are read-only.
- No direct publish action from the visual builder.
- Builder access restricted to `TECH_ADMIN` and `PSYCHOMETRIC_APPROVER`.
- Overlapping interpretation bands rejected.
- Enabled scoring rejected unless items/options and the Watcher checks are valid.
- Publication eligibility rejected without enabled scoring, source pages, and a source scoring rule.
- Existing CSS retained byte-for-byte.

## Executed in this environment

```text
python -m compileall -q .                                  PASS
pytest -q tests/test_frontend_contract.py \
  tests/test_static_security.py tests/test_scoring.py \
  tests/test_watcher.py                                    29 passed
python scripts/watcher_gate.py                             0 Critical / 0 High / 0 Medium
CSS SHA-256                                                 MATCH
Docker Compose YAML parse                                  PASS
```

## Included for connected Docker/CI execution

`tests/test_assessment_builder.py` covers role access, draft creation, option/question/rule persistence, hash rebuilding, overlapping-band rejection, and published-version immutability. Django/PostgreSQL could not be executed in the isolated packaging environment because Django packages and a Docker daemon were unavailable; these tests must run in the supplied Docker/CI environment before production release.
