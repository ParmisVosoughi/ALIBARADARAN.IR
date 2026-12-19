"""Dependency-free fingerprint of migration-relevant model declarations."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

MODEL_NAMES = (
    "TimestampedModel", "Organization", "User", "Role", "Permission", "UserRole",
    "SupervisorCounselorRelation", "StudentProfile", "CounselorStudentRelation",
    "Test", "TestVersion", "TestOptionSet", "TestItem", "TestOption",
    "TestSubscale", "TestSubscaleItem", "ScoringRule", "InterpretationBand",
    "TestApproval", "TestAssignment", "TestAttempt", "TestResponse",
    "ScoreResult", "SubscaleResult", "CounselorReview", "CounselorNote",
    "SupervisorReview", "SupervisorNote", "AuditEvent", "Notification", "SecurityEvent",
)


def _assignment_signature(node: ast.Assign | ast.AnnAssign):
    if isinstance(node, ast.Assign):
        targets = [ast.dump(target, include_attributes=False) for target in node.targets]
        value = node.value
    else:
        targets = [ast.dump(node.target, include_attributes=False)]
        value = node.value
    return {"targets": targets, "value": ast.dump(value, include_attributes=False) if value else None}


def model_schema_payload(path: Path) -> list[dict]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    payload: list[dict] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name not in MODEL_NAMES:
            continue
        record = {
            "name": node.name,
            "bases": [ast.dump(base, include_attributes=False) for base in node.bases],
            "fields": [],
            "meta": [],
            "choices": [],
        }
        for item in node.body:
            if isinstance(item, (ast.Assign, ast.AnnAssign)):
                value = item.value
                is_model_field = isinstance(value, ast.Call) and (
                    isinstance(value.func, ast.Attribute)
                    and isinstance(value.func.value, ast.Name)
                    and value.func.value.id == "models"
                )
                is_manager = isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "UserManager"
                if is_model_field or is_manager:
                    record["fields"].append(_assignment_signature(item))
            elif isinstance(item, ast.ClassDef) and item.name == "Meta":
                for meta_item in item.body:
                    if isinstance(meta_item, (ast.Assign, ast.AnnAssign)):
                        record["meta"].append(_assignment_signature(meta_item))
            elif isinstance(item, ast.ClassDef):
                bases = [ast.unparse(base) for base in item.bases]
                if "models.TextChoices" in bases:
                    choice_values = []
                    for choice_item in item.body:
                        if isinstance(choice_item, (ast.Assign, ast.AnnAssign)):
                            choice_values.append(_assignment_signature(choice_item))
                    record["choices"].append({"name": item.name, "values": choice_values})
        payload.append(record)
    return payload


def model_schema_fingerprint(path: Path) -> str:
    encoded = json.dumps(model_schema_payload(path), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
