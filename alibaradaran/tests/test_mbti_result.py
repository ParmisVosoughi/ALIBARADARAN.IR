"""MBTI result page: personality type + careers, ONLY for the test coded MBTI.

The scoring itself is untouched; these tests cover how the stored subscale
scores are turned into the four percentages / four-letter type, that anything
uncertain falls back to the ordinary score panel, and what the shared template
shows to the student versus the counselor."""
import itertools
from pathlib import Path

import pytest
from django.template.loader import render_to_string

from webui.mbti import AXES, TYPES, build_mbti_result, is_mbti_test_code, poles_in_name

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(counts):
    """1..5 answer scale; `counts` maps subscale name -> number of questions."""
    subscales, number = {}, 1
    for name, count in counts.items():
        subscales[name] = list(range(number, number + count))
        number += count
    return {"options": [{"value": str(i), "label": str(i), "score": i} for i in range(1, 6)], "subscales": subscales}


def _row(name, share, counts):
    """Subscale row whose score sits at `share` (0..1) of its possible range."""
    n = counts[name]
    return {"name": name, "score": round(n * (1 + 4 * share))}


AXIS_COUNTS = {"E": 20, "S": 18, "T": 18, "J": 34}  # direction E/S/T/J, opposite poles reversed


# ------------------------------------------------------------------ code rule
@pytest.mark.parametrize("code,expected", [
    ("MBTI", True), ("mbti", True), ("  Mbti ", True),
    ("MBTI_2", False), ("HOLLAND_TEST", False), ("MULTIPLE_INTELLIGENCES", False), ("", False), (None, False),
])
def test_only_the_mbti_code_matches(code, expected):
    assert is_mbti_test_code(code) is expected


# --------------------------------------------------------------- calculation
def test_four_axis_layout_gives_type_and_percentages():
    # I 54 %, S 54 %, T 61 %, J 56 %  ->  ISTJ
    shares = {"E": 0.46, "S": 0.54, "T": 0.61, "J": 0.56}
    rows = [_row(name, share, AXIS_COUNTS) for name, share in shares.items()]
    result = build_mbti_result(_snapshot(AXIS_COUNTS), rows)
    assert result["code"] == "ISTJ"
    assert [(a["letter"], a["pct"]) for a in result["axes"]] == [("I", 54), ("S", 54), ("T", 61), ("J", 56)]
    assert result["name"] == TYPES["ISTJ"]["name"]
    assert result["jobs"] == TYPES["ISTJ"]["jobs"]


def test_marker_moves_toward_the_dominant_pole():
    # Bar layout: E | I, N | S, T | F, J | P  (left | right). Position = % from the left end.
    rows = [_row(n, s, AXIS_COUNTS) for n, s in {"E": 0.46, "S": 0.54, "T": 0.61, "J": 0.56}.items()]
    axes = {a["css"]: a for a in build_mbti_result(_snapshot(AXIS_COUNTS), rows)["axes"]}
    assert axes["ei"]["pos"] == 54   # I (right) 54 %
    assert axes["sn"]["pos"] == 54   # S (right) 54 %
    assert axes["tf"]["pos"] == 39   # T (left) 61 %
    assert axes["jp"]["pos"] == 44   # J (left) 56 %
    assert (axes["sn"]["left"]["letter"], axes["sn"]["right"]["letter"]) == ("N", "S")


@pytest.mark.parametrize("names", [
    ("E/I", "S/N", "T/F", "J/P"),
    ("E-I", "S - N", "T↔F", "J vs P"),
    ("برون‌گرایی / درون‌گرایی", "حسی - شهودی", "تفکری/احساسی", "قضاوت‌گر - ادراکی"),
    ("Extraversion-Introversion", "Sensing-Intuition", "Thinking-Feeling", "Judging-Perceiving"),
    ("E", "S", "T", "J"),
    ("برون‌گرایی", "حسی", "تفکری", "قضاوت‌گر"),
])
def test_axis_subscale_names_are_recognised(names):
    counts = dict(zip(names, AXIS_COUNTS.values()))
    rows = [_row(name, 0.9, counts) for name in names]  # high score = E, S, T, J
    result = build_mbti_result(_snapshot(counts), rows)
    assert result["code"] == "ESTJ"
    assert all(axis["pct"] == 90 for axis in result["axes"])


def test_eight_pole_layout_uses_both_poles():
    counts = {"E": 10, "I": 10, "S": 9, "N": 9, "T": 9, "F": 9, "J": 17, "P": 17}
    snapshot = _snapshot(counts)
    share = {"E": 1.0, "I": 0.0, "S": 0.0, "N": 1.0, "T": 0.5, "F": 0.25, "J": 0.25, "P": 0.75}
    rows = [_row(name, value, counts) for name, value in share.items()]
    result = build_mbti_result(snapshot, rows)
    assert result["code"] == "ENTP"
    pct = {axis["css"]: axis["pct"] for axis in result["axes"]}
    assert pct == {"ei": 100, "sn": 100, "tf": 63, "jp": 75}


def test_eight_pole_layout_with_persian_names():
    counts = {"برون‌گرا": 10, "درون‌گرا": 10, "حسی": 9, "شهودی": 9, "تفکری": 9, "احساسی": 9, "قضاوت‌گر": 17, "ادراکی": 17}
    rows = [_row(name, 0.5, counts) for name in counts]
    assert build_mbti_result(_snapshot(counts), rows) is not None


def test_a_dead_heat_uses_the_standard_tiebreak_I_N_F_P():
    rows = [_row(name, 0.5, AXIS_COUNTS) for name in AXIS_COUNTS]
    result = build_mbti_result(_snapshot(AXIS_COUNTS), rows)
    assert result["code"] == "INFP"
    assert all(axis["is_tie"] and axis["pct"] == 50 for axis in result["axes"])


def test_answer_scale_starting_at_zero_is_scaled_correctly():
    counts = {"E": 10, "S": 10, "T": 10, "J": 10}
    snapshot = _snapshot(counts)
    snapshot["options"] = [{"value": str(i), "label": str(i), "score": i} for i in range(0, 5)]
    rows = [{"name": name, "score": 40} for name in counts]  # maximum possible on 0..4
    result = build_mbti_result(snapshot, rows)
    assert result["code"] == "ESTJ" and all(a["pct"] == 100 for a in result["axes"])


def test_borderline_axes_are_reported_for_the_counselor():
    rows = [_row(name, share, AXIS_COUNTS) for name, share in {"E": 0.46, "S": 0.9, "T": 0.9, "J": 0.9}.items()]
    result = build_mbti_result(_snapshot(AXIS_COUNTS), rows)
    assert result["borderline"] == ["منبع انرژی (E/I)"]


# ----------------------------------------------------------------- fallbacks
@pytest.mark.parametrize("counts", [
    {"تمرکز ارادی": 10, "تمرکز غیرارادی": 10},                       # not MBTI subscales at all
    {"E": 10, "S": 10, "T": 10},                                     # J/P axis missing
    {"E": 5, "I": 5, "E/I": 5, "S": 5, "T": 5, "J": 5},              # E/I described twice
    {"E S": 5, "T": 5, "J": 5},                                      # one name spanning two axes
    {"E": 5, "E ": 5, "S": 5, "T": 5, "J": 5},                       # same pole twice
    {},
])
def test_uncertain_subscales_fall_back_to_the_ordinary_panel(counts):
    rows = [{"name": name, "score": count * 3} for name, count in counts.items()]
    assert build_mbti_result(_snapshot(counts) if counts else {}, rows) is None


def test_missing_snapshot_information_never_raises():
    rows = [{"name": name, "score": 30} for name in AXIS_COUNTS]
    assert build_mbti_result({}, rows) is None
    assert build_mbti_result(None, rows) is None
    assert build_mbti_result({"options": [{"score": "x"}], "subscales": {"E": [1]}}, rows) is None


def test_pole_names_do_not_collide():
    assert poles_in_name("احساسی") == {"F"}
    assert poles_in_name("حسی") == {"S"}
    assert poles_in_name("درون‌گرایی") == {"I"}
    assert poles_in_name("برون‌گرایی") == {"E"}
    assert poles_in_name("E-I") == {"E", "I"}
    assert poles_in_name("نمره کل") == set()


# ------------------------------------------------------------ profile content
@pytest.mark.parametrize("letters", list(itertools.product(*[(a["first"], a["second"]) for a in AXES])))
def test_every_one_of_the_16_types_has_a_complete_profile(letters):
    profile = TYPES["".join(letters)]
    assert profile["name"] and profile["summary"] and profile["environment"]
    assert len(profile["strengths"]) == 5
    assert len(profile["jobs"]) >= 8 and len(set(profile["jobs"])) == len(profile["jobs"])


# ------------------------------------------------------------------ template
def _context():
    rows = [_row(name, share, AXIS_COUNTS) for name, share in {"E": 0.46, "S": 0.54, "T": 0.61, "J": 0.56}.items()]
    return build_mbti_result(_snapshot(AXIS_COUNTS), rows)


def test_partial_shows_type_bars_and_careers():
    mbti = _context()
    html = render_to_string("webui/_mbti_result.html", {"mbti": mbti, "counselor": False})
    assert "تیپ شخصیتی شما:" in html
    assert "ISTJ" in html and mbti["name"] in html
    assert "خصوصیات شخصیتی" in html and "مسیر شغلی" in html
    for job in mbti["jobs"]:
        assert job in html
    assert "mbti-pos-54" in html and "mbti-pos-39" in html
    assert html.count('type="radio"') == 4
    assert "<script" not in html.lower() and "style=" not in html.lower()  # site CSP: no inline script/style


def test_student_version_has_nothing_counselor_only():
    html = render_to_string("webui/_mbti_result.html", {"mbti": _context(), "counselor": False})
    for forbidden in ("محورهای نزدیک به مرز", "دانش‌آموز:", "Watcher", "پاسخ‌های خام", "بررسی مشاور", "calculation_trace"):
        assert forbidden not in html


def test_counselor_version_lists_borderline_axes():
    html = render_to_string("webui/_mbti_result.html", {"mbti": _context(), "counselor": True})
    assert "تیپ شخصیتی دانش‌آموز:" in html
    assert "محورهای نزدیک به مرز" in html


def test_stylesheet_is_separate_and_covers_every_marker_position():
    css = (ROOT / "static" / "mbti_result.css").read_text(encoding="utf-8")
    for n in range(0, 101):
        assert f".mbti-pos-{n} " in css
    assert "<script" not in css.lower()


@pytest.mark.parametrize("name", ["student_result.html", "attempt_detail.html"])
def test_pages_load_the_mbti_stylesheet_only_when_mbti_context_exists(name):
    source = (ROOT / "webui" / "templates" / "webui" / name).read_text(encoding="utf-8")
    assert "{% if mbti %}<link rel=\"stylesheet\" href=\"{% static 'mbti_result.css' %}\">{% endif %}" in source
    assert source.count("_mbti_result.html") == 1
