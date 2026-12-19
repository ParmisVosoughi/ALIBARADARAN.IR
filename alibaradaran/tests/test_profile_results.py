"""Coloured, personalised result for the DISC and LOWRY_COLORS tests."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest

from webui.profile_tests import build_profile_result, is_profile_test_code, profile_kind

DISC_ROWS = [("سلطه‌گری / Dominance", 15), ("نفوذ / Influence", 9), ("ثبات / Steadiness", 14), ("وظیفه‌شناسی / Conscientiousness", 4)]
LOWRY_ROWS = [("سبز", 22), ("آبی", 10), ("نارنجی", 5), ("طلایی", 16)]


def _rows(pairs, maximum):
    return [{"name": n, "score": s, "max": maximum} for n, s in pairs]


def test_only_the_two_codes_are_profile_tests():
    assert profile_kind("disc") == "disc" and profile_kind(" LOWRY_COLORS ") == "lowry"
    assert not is_profile_test_code("MBTI") and not is_profile_test_code("DISC_COMPAT")


def test_lowry_ranked_by_score_with_dominant_color():
    result = build_profile_result("LOWRY_COLORS", _rows(LOWRY_ROWS, 27))
    assert [r["key"] for r in result["rows"]] == ["GREEN", "GOLD", "BLUE", "ORANGE"]
    assert result["rows"][0]["is_top"] and not result["rows"][1]["is_top"]
    assert "سبز" in result["headline"] and not result["is_mixed"]
    assert [d["key"] for d in result["descriptions"]] == ["GREEN", "BLUE", "ORANGE", "GOLD"]  # fixed order
    assert result["rows"][0]["level"] == "high" and result["rows"][3]["level"] == "low"


def test_disc_close_scores_make_a_mixed_profile():
    result = build_profile_result("DISC", _rows(DISC_ROWS, 18))
    assert result["is_mixed"] and "ترکیبی" in result["headline"]
    assert {r["key"] for r in result["rows"] if r["is_top"]} == {"D", "S"}


def test_unmappable_subscales_give_none():
    assert build_profile_result("DISC", _rows(DISC_ROWS[:3], 18)) is None
    assert build_profile_result("DISC", _rows([("x", 1)] * 4, 18)) is None
    assert build_profile_result("DISC", [{"name": n, "score": s, "max": None} for n, s in DISC_ROWS]) is None
    assert build_profile_result("MBTI", _rows(DISC_ROWS, 18)) is None
