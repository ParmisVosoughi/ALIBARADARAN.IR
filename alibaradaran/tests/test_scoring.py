import pytest
from assessment_defs import get_assessment
from scoring import ScoringError, score_assessment


def responses(definition, value):
    return {item["number"]: value for item in definition["items"]}


def test_focus_scores_only_source_defined_subscales():
    definition = get_assessment("FOCUS_SAVARI")
    result = score_assessment(definition, responses(definition, "5"))
    assert result.total_score is None
    assert result.subscales == {"تمرکز ارادی": 40, "تمرکز غیرارادی": 25}
    assert result.classification == ""


def test_stress_boundary_is_source_exact():
    definition = get_assessment("STRESS_EVERLY_GIRDANO")
    low = responses(definition, "D")
    high = responses(definition, "D")
    for item in range(1, 6):
        high[item] = "A"
    low_result = score_assessment(definition, low)
    high_result = score_assessment(definition, high)
    assert low_result.total_score == 0
    assert low_result.classification == "نوع ب"
    assert high_result.total_score == 5
    assert high_result.classification == "احتمال وجود بعضی عناصر نوع الف"


def test_tuckman_integer_range():
    definition = get_assessment("PROCRASTINATION_TUCKMAN")
    minimum = score_assessment(definition, responses(definition, "1"))
    maximum = score_assessment(definition, responses(definition, "4"))
    assert minimum.total_score == 16
    assert maximum.total_score == 64
    assert isinstance(maximum.total_score, int)


def test_smart_goal_bands_cover_defined_range():
    definition = get_assessment("SMART_GOAL_CHECKLIST")
    low = score_assessment(definition, responses(definition, "0"))
    mid_values = responses(definition, "0")
    for item in range(1, 8):
        mid_values[item] = "1"
    mid = score_assessment(definition, mid_values)
    high = score_assessment(definition, responses(definition, "1"))
    assert low.classification == "نیازمند بازنگری اساسی در هدف‌گزینی"
    assert mid.total_score == 7 and mid.classification == "وضعیت متوسط"
    assert high.total_score == 20 and high.classification == "اهداف کاملاً مشخص و هوشمندانه"


def test_missing_response_is_rejected():
    definition = get_assessment("FOCUS_SAVARI")
    with pytest.raises(ScoringError):
        score_assessment(definition, {1: "1"})


def test_ambiguous_instrument_is_disabled():
    definition = get_assessment("RESILIENCE_CD_RISC")
    with pytest.raises(ScoringError):
        score_assessment(definition, {})


def test_every_enabled_option_is_scored_and_traceable():
    from assessment_defs import all_assessments

    for definition in all_assessments():
        if not definition.get("scoringEnabled"):
            continue
        for option in definition["options"]:
            result = score_assessment(definition, responses(definition, str(option["value"])))
            assert len(result.trace["items"]) == definition["itemCount"]
            assert all(isinstance(item["score"], int) for item in result.trace["items"])
            assert all(item["value"] == str(option["value"]) for item in result.trace["items"])


def test_all_enabled_interpretation_boundaries_have_no_gap_or_overlap():
    from assessment_defs import all_assessments

    for definition in all_assessments():
        if not definition.get("scoringEnabled") or definition.get("totalMode") == "none":
            continue
        options = sorted(int(option["score"]) for option in definition["options"])
        theoretical_min = definition["itemCount"] * min(options)
        theoretical_max = definition["itemCount"] * max(options)
        bands = definition.get("interpretationBands", [])
        if not bands:
            continue
        covered = []
        for score in range(theoretical_min, theoretical_max + 1):
            matches = [band for band in bands if score >= int(band["min"]) and (band.get("maxExclusive") is None or score < int(band["maxExclusive"]))]
            assert len(matches) == 1, (definition["code"], score, matches)
            covered.append(score)
        assert covered[0] == theoretical_min and covered[-1] == theoretical_max


def test_reverse_scoring_formula_for_every_declared_reverse_item():
    from assessment_defs import all_assessments

    for definition in all_assessments():
        if not definition.get("scoringEnabled"):
            continue
        reverse = set(map(int, definition.get("reverseItems", [])))
        if not reverse:
            continue
        low_option = min(definition["options"], key=lambda option: int(option["score"]))
        result = score_assessment(definition, responses(definition, str(low_option["value"])))
        low = min(int(option["score"]) for option in definition["options"])
        high = max(int(option["score"]) for option in definition["options"])
        for item in result.trace["items"]:
            expected = high if item["item"] in reverse else low
            assert item["score"] == expected


def _reverse_subscale_definition():
    """A minimal 2-item, 2-subscale definition where item 1 is declared
    reverse *globally*, but is only meant to score reverse inside subscale A
    and direct inside subscale B — the scenario this feature exists for."""
    return {
        "code": "TEST_SUBSCALE_REVERSE",
        "items": [
            {"number": 1, "text": "q1", "required": True},
            {"number": 2, "text": "q2", "required": True},
        ],
        "options": [
            {"value": "1", "label": "کم", "score": 1},
            {"value": "2", "label": "متوسط", "score": 2},
            {"value": "3", "label": "زیاد", "score": 3},
            {"value": "4", "label": "خیلی زیاد", "score": 4},
        ],
        "reverseItems": [1],
        "directItems": [2],
        "subscales": {"A": [1, 2], "B": [1, 2]},
        "subscaleReverseItems": {"A": [1], "B": []},
        "totalMode": "sum",
        "scoringEnabled": True,
    }


def test_subscale_reverse_override_is_independent_per_subscale():
    definition = _reverse_subscale_definition()
    # Item 1 answered "1" (raw=1): reverse gives 4+1-1=4, direct keeps it 1.
    # Item 2 answered "3" (raw=3), never reversed anywhere.
    result = score_assessment(definition, {1: "1", 2: "3"})
    assert result.subscales["A"] == 4 + 3   # item 1 reversed in A -> 4, item 2 -> 3
    assert result.subscales["B"] == 1 + 3   # item 1 direct in B -> 1, item 2 -> 3
    # The global/total-score view of item 1 still follows definition["reverseItems"].
    item_1_trace = next(t for t in result.trace["items"] if t["item"] == 1)
    assert item_1_trace["reverse"] is True
    assert item_1_trace["score"] == 4
    assert result.total_score == 4 + 3  # total uses the global reverse flag


def test_subscale_without_reverse_override_falls_back_to_global_flag():
    """Definitions built before this feature (no subscaleReverseItems key)
    must keep scoring exactly as before: subscale sums follow the item's
    global reverseItems flag."""
    definition = _reverse_subscale_definition()
    del definition["subscaleReverseItems"]
    result = score_assessment(definition, {1: "1", 2: "3"})
    assert result.subscales["A"] == 4 + 3
    assert result.subscales["B"] == 4 + 3  # both subscales follow the global flag now
