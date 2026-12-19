"""Actor phase: execute deterministic score calculation from a published snapshot."""
from __future__ import annotations

from assessment_defs import get_assessment
from scoring import ScoredAssessment, score_assessment


def run_actor(assessment_code: str, responses: dict[int, str | int]) -> ScoredAssessment:
    return score_assessment(get_assessment(assessment_code), responses)
