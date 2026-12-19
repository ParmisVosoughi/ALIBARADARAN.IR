from assessment_defs import all_assessments, get_assessment
from watcher import approved, inspect_definition


def test_catalog_has_no_enabled_critical_or_high_findings():
    for definition in all_assessments():
        findings = inspect_definition(definition)
        assert approved(findings), (definition["code"], findings)


def test_watcher_rejects_ambiguous_enabled_definition():
    definition = dict(get_assessment("RESILIENCE_CD_RISC"))
    definition["scoringEnabled"] = True
    definition["publicationEligible"] = True
    findings = inspect_definition(definition)
    assert not approved(findings)
    assert any(item.code == "AMBIGUOUS_ENABLED_TEST" for item in findings)
