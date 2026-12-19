"""Curriculum tree for the study-plan form (رشته › پایه › درس › فصل › مبحث).

Source: the Lernito topic tree (متوسطه ۲). The same JSON file is served to the
browser (static/data/study_catalog.json) so the counselor's pickers and the
server-side validation always agree.
"""
import json
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parents[1] / "static" / "data" / "study_catalog.json"


@lru_cache(maxsize=1)
def load_catalog() -> dict:
    """{رشته: {پایه: {درس: {فصل: [مبحث, ...]}}}}"""
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def catalog_subjects(grade: str) -> set:
    """Every subject name the catalog knows for a grade (any رشته)."""
    return {subject for grades in load_catalog().values() for subject in grades.get(grade, {})}
