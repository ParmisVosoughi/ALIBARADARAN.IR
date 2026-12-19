from webui import course_rules as r


def _q(correct=1):
    return {"text": "q", "options": ["a", "b", "c"], "correct": correct, "explanation": ""}


def test_grade_and_stars():
    qs = [_q(1), _q(0), _q(2), _q(1)]
    assert r.grade(qs, {"0": "1", "1": "0", "2": "2", "3": "0"}) == (75, [3])
    assert r.grade(qs, {}) == (0, [0, 1, 2, 3])
    assert (r.stars_for(95), r.stars_for(80), r.stars_for(70)) == (3, 2, 1)


def test_points_and_levels():
    assert r.base_points(100, 80) == 80
    assert r.bonus_points(100, 1, 5) == 25
    assert r.bonus_points(100, 2, 50) == 8
    assert r.bonus_points(100, 3, 200) == 0
    assert r.level_for(0)["number"] == 1 and r.level_for(120)["number"] == 2
    assert r.level_for(99999)["pct"] == 100


def test_clean_questions_validation():
    ok, err = r.clean_questions([{"text": "x", "options": ["a", "b"], "correct": 0}])
    assert ok and not err
    assert r.clean_questions([{"text": "x", "options": ["a"], "correct": 0}])[1]
    assert r.clean_questions([{"text": "x", "options": ["a", "b"], "correct": -1}])[1]
    assert r.clean_questions("bad")[1]
