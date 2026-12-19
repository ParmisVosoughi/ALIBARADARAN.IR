"""Frozen initial schema for the psychometric platform.

The model declarations used here live in ``frozen_0001_models`` under an
alternate app label. Relation labels are rewritten to ``platform_core`` before
CreateModel operations are built. Runtime model edits therefore cannot mutate
this migration's historical state.
"""
from django.db import migrations
from django.db.migrations.state import ModelState

from platform_core import frozen_0001_models as frozen_models

MODEL_ORDER = [
    "Organization", "User", "Role", "Permission", "UserRole",
    "SupervisorCounselorRelation", "StudentProfile", "CounselorStudentRelation",
    "Test", "TestVersion", "TestOptionSet", "TestItem", "TestOption",
    "TestSubscale", "TestSubscaleItem", "ScoringRule", "InterpretationBand",
    "TestApproval", "TestAssignment", "TestAttempt", "TestResponse",
    "ScoreResult", "SubscaleResult", "CounselorReview", "CounselorNote",
    "SupervisorReview", "SupervisorNote", "AuditEvent", "Notification", "SecurityEvent",
]


def _runtime_label(value):
    if isinstance(value, str):
        return value.replace("platform_core_initial.", "platform_core.")
    if hasattr(value, "_meta"):
        label = value._meta.label_lower
        return label.replace("platform_core_initial.", "platform_core.")
    return value


def _rewrite_field_relation(field):
    remote = getattr(field, "remote_field", None)
    if remote is None:
        return field
    remote.model = _runtime_label(remote.model)
    if getattr(remote, "through", None) is not None:
        remote.through = _runtime_label(remote.through)
    for attribute in ("related_name", "related_query_name"):
        value = getattr(remote, attribute, None)
        if isinstance(value, str):
            setattr(remote, attribute, value.replace("platform_core_initial", "platform_core"))
    return field


def create_model_operation(name):
    state = ModelState.from_model(getattr(frozen_models, name), exclude_rels=False)
    fields = [(field_name, _rewrite_field_relation(field)) for field_name, field in state.fields.items()]
    bases = tuple(_runtime_label(base) for base in state.bases)
    return migrations.CreateModel(
        name=state.name,
        fields=fields,
        options=state.options,
        bases=bases,
        managers=state.managers,
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = [("auth", "0012_alter_user_first_name_max_length")]
    operations = [create_model_operation(name) for name in MODEL_ORDER]
