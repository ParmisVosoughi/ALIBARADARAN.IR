"""Configuration-driven assessment catalog compatibility module.

The canonical source is data/assessment_catalog.json. Ambiguous instruments have
empty items/options and scoringEnabled=false; callers must never infer missing data.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent / "data" / "assessment_catalog.json"


@lru_cache(maxsize=1)
def all_assessments() -> list[dict]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def get_assessment(code: str) -> dict:
    for assessment in all_assessments():
        if assessment["code"] == code:
            return assessment
    raise KeyError(code)


ASSESSMENTS = {item["code"]: item for item in all_assessments()}
READY_ASSESSMENTS = {code: item for code, item in ASSESSMENTS.items() if item.get("scoringEnabled") and item.get("publicationEligible")}
