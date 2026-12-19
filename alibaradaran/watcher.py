"""Independent Watcher validations for source fidelity and scoring output."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class WatcherFinding:
    severity: str
    code: str
    message: str


def inspect_definition(definition: dict) -> list[WatcherFinding]:
    findings: list[WatcherFinding] = []
    enabled = bool(definition.get("scoringEnabled"))
    items = definition.get("items", [])
    options = definition.get("options", [])
    if enabled and (not items or not options):
        findings.append(WatcherFinding("CRITICAL", "INCOMPLETE_ENABLED_TEST", "Enabled test has missing items/options"))
    declared = int(definition.get("itemCount", 0))
    if items and len(items) != declared:
        findings.append(WatcherFinding("HIGH", "ITEM_COUNT_MISMATCH", f"Declared {declared}; found {len(items)}"))
    numbers = [int(item["number"]) for item in items]
    if numbers and sorted(numbers) != list(range(1, declared + 1)):
        findings.append(WatcherFinding("HIGH", "ITEM_SEQUENCE", "Items are not a complete 1-based sequence"))
    known = set(numbers)
    if enabled:
        for name, mapped in definition.get("subscales", {}).items():
            try:
                unknown = set(map(int, mapped)) - known
            except (TypeError, ValueError):
                findings.append(WatcherFinding("HIGH", "SUBSCALE_MAPPING_INVALID", f"{name}: invalid mapping"))
                continue
            if unknown:
                findings.append(WatcherFinding("HIGH", "SUBSCALE_UNKNOWN_ITEM", f"{name}: {sorted(unknown)}"))
        subscale_items = {
            name: {int(number) for number in mapped}
            for name, mapped in definition.get("subscales", {}).items()
            if all(isinstance(number, (int, str)) for number in mapped)
        }
        for name, reverse_mapped in definition.get("subscaleReverseItems", {}).items():
            try:
                reverse_numbers = set(map(int, reverse_mapped))
            except (TypeError, ValueError):
                findings.append(WatcherFinding("HIGH", "SUBSCALE_REVERSE_MAPPING_INVALID", f"{name}: invalid reverse mapping"))
                continue
            allowed = subscale_items.get(name, known)
            outside = reverse_numbers - allowed
            if outside:
                findings.append(WatcherFinding("HIGH", "SUBSCALE_REVERSE_UNKNOWN_ITEM", f"{name}: {sorted(outside)}"))
    bands = sorted(definition.get("interpretationBands", []), key=lambda b: int(b["min"]))
    for previous, current in zip(bands, bands[1:]):
        previous_max = previous.get("maxExclusive")
        if previous_max is None or int(current["min"]) < int(previous_max):
            findings.append(WatcherFinding("HIGH", "OVERLAPPING_BANDS", "Interpretation bands overlap"))
    if definition.get("blockingAmbiguities") and enabled:
        findings.append(WatcherFinding("CRITICAL", "AMBIGUOUS_ENABLED_TEST", "Test with blocking ambiguities is enabled"))
    return findings


def inspect_score(definition: dict, responses: Mapping[int, str], scored) -> list[WatcherFinding]:
    findings = inspect_definition(definition)
    if scored.total_score is not None and not isinstance(scored.total_score, int):
        findings.append(WatcherFinding("HIGH", "NON_INTEGER_SCORE", "Total score is not integer"))
    if set(scored.subscales) != set(definition.get("subscales", {})):
        findings.append(WatcherFinding("HIGH", "SUBSCALE_OUTPUT_MISMATCH", "Output subscales differ from definition"))
    return findings


def approved(findings: list[WatcherFinding]) -> bool:
    return not any(item.severity in {"CRITICAL", "HIGH"} for item in findings)
