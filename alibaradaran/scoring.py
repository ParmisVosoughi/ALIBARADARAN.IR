"""Deterministic integer-only scoring engine used by Django services and tests."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


class ScoringError(ValueError):
    pass


@dataclass(frozen=True)
class ScoredAssessment:
    total_score: int | None
    classification: str
    interpretation_text: str
    subscales: dict[str, int]
    trace: dict


def _normalize_responses(definition: dict, responses: Mapping[int | str, str | int]) -> dict[int, str]:
    normalized = {int(key): str(value) for key, value in responses.items()}
    expected = {int(item["number"]) for item in definition.get("items", []) if item.get("required", True)}
    missing = expected - normalized.keys()
    extra = normalized.keys() - {int(item["number"]) for item in definition.get("items", [])}
    if missing:
        raise ScoringError(f"Missing required responses: {sorted(missing)}")
    if extra:
        raise ScoringError(f"Unknown item numbers: {sorted(extra)}")
    return normalized


def score_bounds(definition: dict) -> dict | None:
    """Derive the maximum achievable total/subscale scores from the assessment
    definition itself (item count x max option score per item), matching the
    same rules used by score_assessment. Never invents a value: returns None
    when the definition does not contain enough information to compute it.
    """
    items = definition.get("items", [])
    options = definition.get("options", [])
    if not items or not options:
        return None
    try:
        score_max = max(int(option["score"]) for option in options)
    except (KeyError, TypeError, ValueError):
        return None
    total_mode = definition.get("totalMode", "sum")
    total_max = None if total_mode == "none" else score_max * len(items)
    subscale_max = {
        name: score_max * len(numbers)
        for name, numbers in definition.get("subscales", {}).items()
    }
    return {"total": total_max, "subscales": subscale_max}


def score_assessment(definition: dict, responses: Mapping[int | str, str | int]) -> ScoredAssessment:
    items = definition.get("items", [])
    options = definition.get("options", [])
    if not items or not options:
        raise ScoringError("Assessment definition is incomplete")

    normalized = _normalize_responses(definition, responses)
    score_map = {str(option["value"]): int(option["score"]) for option in options}
    label_map = {str(option["value"]): str(option["label"]) for option in options}
    reverse_items = {int(number) for number in definition.get("reverseItems", [])}
    # Per-subscale reverse overrides: a question can be reverse-scored inside
    # one subscale and direct inside another, independent of both its own
    # global reverseItems flag and any other subscale it also belongs to. A
    # subscale absent from this map (older/unmigrated definitions) simply has
    # no overrides, so every one of its items falls back to the global flag.
    subscale_reverse_items = {
        name: {int(number) for number in numbers}
        for name, numbers in definition.get("subscaleReverseItems", {}).items()
    }
    option_scores = sorted(set(score_map.values()))
    score_min, score_max = min(option_scores), max(option_scores)

    item_scores: dict[int, int] = {}
    raw_scores: dict[int, int] = {}
    trace_items: list[dict] = []
    for item in items:
        number = int(item["number"])
        value = normalized[number]
        if value not in score_map:
            raise ScoringError(f"Invalid option for item {number}")
        raw_score = score_map[value]
        raw_scores[number] = raw_score
        scored = score_min + score_max - raw_score if number in reverse_items else raw_score
        item_scores[number] = scored
        trace_items.append({"item": number, "value": value, "label": label_map[value], "raw_score": raw_score, "reverse": number in reverse_items, "score": scored})

    subscales: dict[str, int] = {}
    for name, numbers in definition.get("subscales", {}).items():
        sub_reverse = subscale_reverse_items.get(name)
        if sub_reverse is None:
            # No per-subscale overrides recorded for this subscale: reuse the
            # already-reversed item scores (identical to prior behavior).
            subscales[name] = sum(item_scores[int(number)] for number in numbers)
            continue
        total = 0
        for number in numbers:
            number = int(number)
            raw = raw_scores[number]
            total += score_min + score_max - raw if number in sub_reverse else raw
        subscales[name] = total
    total_mode = definition.get("totalMode", "sum")
    total = None if total_mode == "none" else sum(item_scores.values())
    classification = ""
    interpretation = definition.get("interpretationText", "") or ""
    if total is not None:
        matched = []
        for band in definition.get("interpretationBands", []):
            minimum = int(band["min"])
            maximum = band.get("maxExclusive")
            if total >= minimum and (maximum is None or total < int(maximum)):
                matched.append(band)
        if len(matched) > 1:
            raise ScoringError("Overlapping interpretation bands")
        if matched:
            classification = str(matched[0].get("label", ""))
            interpretation = str(matched[0].get("text", ""))

    return ScoredAssessment(
        total_score=total,
        classification=classification,
        interpretation_text=interpretation,
        subscales=subscales,
        trace={"engine": "integer-v1", "items": trace_items, "total_mode": total_mode, "total": total, "subscales": subscales},
    )
