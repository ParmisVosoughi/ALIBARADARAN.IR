"""View-model of the redesigned DISC / LOWRY_COLORS result page."""
from webui.profile_dashboard import build_profile_dashboard
from webui.profile_tests import build_profile_result

DISC = [("سلطه‌گری / Dominance", 15), ("نفوذ / Influence", 9), ("ثبات / Steadiness", 14), ("وظیفه‌شناسی / Conscientiousness", 4)]
LOWRY = [("سبز", 22), ("آبی", 10), ("نارنجی", 5), ("طلایی", 16)]


def _dash(code, pairs, maximum):
    return build_profile_dashboard(build_profile_result(code, [{"name": n, "score": s, "max": maximum} for n, s in pairs]))


def test_none_without_profile():
    assert build_profile_dashboard(None) is None


def test_lowry_donut_shares_sum_to_100_and_follow_scores():
    d = _dash("LOWRY_COLORS", LOWRY, 27)
    assert d["radar"] is None and not d["is_disc"]
    assert abs(sum(s["share"] for s in d["donut"]) - 100) <= 2
    assert d["dominant"]["key"] == "GREEN"
    assert d["strengths"] and d["attention"] and d["recommendations"] and d["characteristics"]


def test_disc_overall_and_radar():
    d = _dash("DISC", DISC, 18)
    assert d["is_disc"] and d["donut"] is None and len(d["radar"]["axes"]) == 4
    assert d["overall"] == round(sum(round(s / 18 * 100) for _, s in DISC) / 4)


def test_balanced_profile_has_no_dominant():
    d = _dash("LOWRY_COLORS", [(n, 14) for n, _ in LOWRY], 27)
    assert d["dominant"] is None
