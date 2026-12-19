from types import SimpleNamespace as NS

from webui import psych_roadmap as pr


class _QS(list):
    def all(self):
        return self


def _attempt(options, n, subs, sub_scores, total, mode="sum"):
    snap = {"items": [{"number": i} for i in range(1, n + 1)],
            "options": [{"value": str(o), "score": o} for o in options],
            "subscales": subs, "totalMode": mode}
    result = NS(total_score=total, subscale_results=_QS(NS(name=k, score=v) for k, v in sub_scores.items()))
    return NS(execution_snapshot=snap, score_result=result)


def test_classification_and_direction():
    assert pr.classify_test("TEST_ANXIETY_FRIEDMAN", "x") == ("anxiety", pr.HIGHER_BETTER)
    assert pr.classify_test("ANY", "پرسشنامه کمال‌گرایی") == ("perfectionism", pr.HIGHER_WORSE)
    assert pr.classify_test("FOCUS_SAVARI", "x")[1] == pr.NO_DIRECTION
    assert pr.classify_test("ZZZ", "آزمون ناشناس") == (None, pr.NO_DIRECTION)


def test_measure_total_and_subscales():
    assert abs(pr.measure_attempt(_attempt([0, 1], 14, {}, {}, 10))["norm"] - 10 / 14) < 1e-9
    r = pr.measure_attempt(_attempt([1, 2, 3, 4, 5], 8, {"s": list(range(8))}, {"s": 32}, None, "disabled"))
    assert r["basis"] == "subscales" and abs(r["norm"] - 0.75) < 1e-9
    assert pr.measure_attempt(_attempt([1], 3, {}, {}, 3)) is None


def test_bands():
    assert [pr.band_for(x)[0] for x in (2.9, 3, 5, 7)] == ["ok", "watch", "worry", "critical"]


def test_insights_safety():
    tones = {i["tone"] for i in pr._insights({"depression": 7.5})}
    assert "safety" in tones
