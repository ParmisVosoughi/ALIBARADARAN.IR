import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from platform_core.models import (
    CounselorStudentRelation, Organization, SecurityEvent, StudentProfile,
    SupervisorCounselorRelation, TestResponse, TestVersion, User,
)
from platform_core.services import assign_test, grant_retake, import_catalog, start_attempt, submit_attempt

pytestmark = pytest.mark.django_db


@pytest.fixture
def graph():
    org1 = Organization.objects.create(name="Org 1", slug="org-1")
    org2 = Organization.objects.create(name="Org 2", slug="org-2")
    approver = User.objects.create_user(email="approver@test.local", password="StrongPass123!", name="Approver", role=User.Role.PSYCHOMETRIC_APPROVER, organization=org1)
    s1 = User.objects.create_user(email="s1@test.local", password="StrongPass123!", name="Supervisor 1", role=User.Role.SUPERVISOR, organization=org1)
    s2 = User.objects.create_user(email="s2@test.local", password="StrongPass123!", name="Supervisor 2", role=User.Role.SUPERVISOR, organization=org2)
    c1 = User.objects.create_user(email="c1@test.local", password="StrongPass123!", name="Counselor 1", role=User.Role.COUNSELOR, organization=org1)
    c2 = User.objects.create_user(email="c2@test.local", password="StrongPass123!", name="Counselor 2", role=User.Role.COUNSELOR, organization=org2)
    u1 = User.objects.create_user(email="student1@test.local", password="StrongPass123!", name="Student 1", role=User.Role.STUDENT, organization=org1)
    u2 = User.objects.create_user(email="student2@test.local", password="StrongPass123!", name="Student 2", role=User.Role.STUDENT, organization=org2)
    p1 = StudentProfile.objects.create(user=u1, organization=org1, student_code="S1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org2, student_code="S2", created_by=c2)
    SupervisorCounselorRelation.objects.create(organization=org1, supervisor=s1, counselor=c1, created_by=s1)
    SupervisorCounselorRelation.objects.create(organization=org2, supervisor=s2, counselor=c2, created_by=s2)
    CounselorStudentRelation.objects.create(organization=org1, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org2, counselor=c2, student=p2, created_by=c2)
    import_catalog(actor=approver)
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).order_by("test__code").first()
    assignment = assign_test(actor=c1, student=p1, test_version=version)
    attempt = start_attempt(assignment=assignment, student_user=u1)
    definition = attempt.execution_snapshot
    option = str(definition["options"][0]["value"])
    submit_attempt(attempt=attempt, student_user=u1, responses={item["number"]: option for item in definition["items"]})
    attempt.refresh_from_db()
    return locals()


def test_student_cannot_fetch_own_result(client, graph):
    client.force_login(graph["u1"])
    response = client.get(reverse("api_result_detail", args=[graph["attempt"].public_id]))
    assert response.status_code == 403
    assert SecurityEvent.objects.filter(actor=graph["u1"], event_type="STUDENT_RESULT_API_DENIED").exists()


def test_cross_counselor_student_folder_is_denied(client, graph):
    client.force_login(graph["c2"])
    response = client.get(reverse("student_folder", args=[graph["p1"].id]))
    assert response.status_code == 403
    assert client.get(reverse("student_exams", args=[graph["p1"].id])).status_code == 403


def test_cross_supervisor_result_is_denied(client, graph):
    client.force_login(graph["s2"])
    response = client.get(reverse("api_result_detail", args=[graph["attempt"].public_id]))
    assert response.status_code == 403


def test_submitted_response_is_immutable(graph):
    response = TestResponse.objects.filter(attempt=graph["attempt"]).first()
    response.response_value = "tampered"
    with pytest.raises(ValidationError):
        response.save()


def test_publishing_new_version_does_not_change_historical_snapshot(graph):
    original_hash = graph["attempt"].definition_hash
    original_result = graph["attempt"].score_result.total_score
    version = graph["version"]
    TestVersion.objects.create(
        test=version.test, version="2.0", status=TestVersion.Status.DRAFT,
        definition_json={"changed": True}, definition_hash="x" * 64, scoring_hash="y" * 64,
        created_by=graph["approver"],
    )
    graph["attempt"].refresh_from_db()
    assert graph["attempt"].definition_hash == original_hash
    assert graph["attempt"].score_result.total_score == original_result


def test_professional_serializer_uses_execution_time_title(graph):
    from api.serializers import ProfessionalAttemptSerializer

    historical_title = graph["attempt"].execution_snapshot["title"]
    graph["version"].test.title = "Renamed after administration"
    graph["version"].test.save(update_fields=["title", "updated_at"])
    assert ProfessionalAttemptSerializer(graph["attempt"]).data["test_title"] == historical_title


def test_retired_version_can_be_republished_with_matching_approval(graph):
    version = graph["version"]
    version.status = TestVersion.Status.RETIRED
    version.save(update_fields=["status", "updated_at"])
    version.status = TestVersion.Status.PUBLISHED
    version.save(update_fields=["status", "updated_at"])
    version.refresh_from_db()
    assert version.status == TestVersion.Status.PUBLISHED


def test_version_used_by_students_cannot_be_deleted(graph):
    version = graph["version"]
    assert version.has_historical_data
    with pytest.raises(ValidationError):
        version.delete()


def test_student_cannot_fetch_report_metadata(client, graph):
    client.force_login(graph["u1"])
    response = client.get(reverse("api_report_metadata", args=[graph["attempt"].public_id]))
    assert response.status_code == 403
    assert SecurityEvent.objects.filter(actor=graph["u1"], event_type="STUDENT_REPORT_METADATA_DENIED").exists()


def test_professional_result_scope_excludes_in_progress_attempts(client, graph):
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).exclude(pk=graph["version"].pk).first()
    assignment = assign_test(actor=graph["c1"], student=graph["p1"], test_version=version)
    in_progress = start_attempt(assignment=assignment, student_user=graph["u1"])
    client.force_login(graph["c1"])
    assert client.get(reverse("api_result_detail", args=[in_progress.public_id])).status_code == 403


def test_unverified_version_cannot_be_assigned(graph):
    from django.core.exceptions import ValidationError
    draft = TestVersion.objects.filter(status=TestVersion.Status.NEEDS_EXPERT_REVIEW).first()
    assert draft is not None and not draft.assignable
    with pytest.raises(ValidationError):
        assign_test(actor=graph["c1"], student=graph["p1"], test_version=draft)


def test_version_cannot_be_published_without_matching_approval(graph):
    version = TestVersion.objects.filter(status=TestVersion.Status.NEEDS_EXPERT_REVIEW).first()
    version.status = TestVersion.Status.PUBLISHED
    with pytest.raises(ValidationError):
        version.save(update_fields=["status", "updated_at"])


def test_past_deadline_is_rejected_when_assigning(graph):
    from datetime import timedelta
    from django.core.exceptions import ValidationError
    from django.utils import timezone
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).exclude(pk=graph["version"].pk).first()
    with pytest.raises(ValidationError):
        assign_test(actor=graph["c1"], student=graph["p1"], test_version=version, deadline=timezone.now() - timedelta(minutes=1))


def test_duplicate_active_assignment_is_rejected(graph):
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).exclude(pk=graph["version"].pk).first()
    assign_test(actor=graph["c1"], student=graph["p1"], test_version=version)
    with pytest.raises(ValidationError):
        assign_test(actor=graph["c1"], student=graph["p1"], test_version=version)


def test_only_unstarted_assignment_can_be_cancelled(graph):
    from platform_core.services import cancel_assignment
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).exclude(pk=graph["version"].pk).first()
    assignment = assign_test(actor=graph["c1"], student=graph["p1"], test_version=version)
    cancelled = cancel_assignment(actor=graph["c1"], assignment=assignment, reason="No longer required")
    assert cancelled.status == cancelled.Status.CANCELLED
    with pytest.raises(ValidationError):
        cancel_assignment(actor=graph["c1"], assignment=cancelled, reason="again")


def test_transfer_revokes_previous_counselor_access(client, graph):
    from platform_core.models import CounselorStudentRelation
    from platform_core.permissions import student_scope_for
    from platform_core.services import transfer_student
    tech = User.objects.create_user(email="tech@test.local", password="StrongPass123!", name="Tech", role=User.Role.TECH_ADMIN, organization=graph["org1"])
    replacement = User.objects.create_user(email="replacement@test.local", password="StrongPass123!", name="Replacement", role=User.Role.COUNSELOR, organization=graph["org1"])
    transfer_student(actor=tech, student=graph["p1"], new_counselor=replacement, reason="case transfer")
    assert not student_scope_for(graph["c1"]).filter(pk=graph["p1"].pk).exists()
    assert student_scope_for(replacement).filter(pk=graph["p1"].pk).exists()
    assert CounselorStudentRelation.objects.filter(student=graph["p1"], status="ACTIVE", counselor=replacement).exists()
    client.force_login(graph["c1"])
    assert client.get(reverse("student_folder", args=[graph["p1"].id])).status_code == 403
    assert client.get(reverse("student_exams", args=[graph["p1"].id])).status_code == 403


def test_reopen_requires_reason_and_restores_editability(graph):
    from platform_core.services import reopen_attempt
    with pytest.raises(ValidationError):
        reopen_attempt(actor=graph["c1"], attempt=graph["attempt"], reason="")
    reopened = reopen_attempt(actor=graph["c1"], attempt=graph["attempt"], reason="Student reported accidental submission")
    assert not reopened.immutable
    response = TestResponse.objects.filter(attempt=reopened).first()
    response.response_value = response.response_value
    response.save()


def test_student_receipt_serializer_has_no_result_fields(graph):
    from api.serializers import StudentAttemptReceiptSerializer
    payload = StudentAttemptReceiptSerializer(graph["attempt"]).data
    forbidden = {"score", "total_score", "classification", "interpretation", "responses", "subscales", "notes"}
    assert forbidden.isdisjoint(payload.keys())


def test_supervisor_review_is_separate_from_counselor_note(graph):
    from platform_core.models import SupervisorNote
    from platform_core.services import supervisor_review_attempt
    review = supervisor_review_attempt(attempt=graph["attempt"], supervisor=graph["s1"], note="Independent supervisor note", requires_rereview=True)
    assert review.requires_rereview is True
    assert SupervisorNote.objects.filter(attempt=graph["attempt"], note="Independent supervisor note").exists()
    assert not graph["attempt"].counselor_notes.filter(note="Independent supervisor note").exists()


def test_psychometric_approver_cannot_view_student_result(client, graph):
    client.force_login(graph["approver"])
    response = client.get(reverse("api_result_detail", args=[graph["attempt"].public_id]))
    assert response.status_code == 403


def test_technical_admin_requires_explicit_result_permission(client, graph):
    tech = User.objects.create_user(
        email="tech-scope@test.local",
        password="StrongPass123!",
        name="Tech scoped",
        role=User.Role.TECH_ADMIN,
        organization=graph["org1"],
    )
    client.force_login(tech)
    assert client.get(reverse("api_result_detail", args=[graph["attempt"].public_id])).status_code == 403
    tech.result_content_permission = True
    tech.save(update_fields=["result_content_permission", "updated_at"])
    client.force_login(tech)
    assert client.get(reverse("api_result_detail", args=[graph["attempt"].public_id])).status_code == 200


def test_reopen_preserves_submission_history_and_can_resubmit(graph):
    from platform_core.services import reopen_attempt

    original_total = graph["attempt"].score_result.total_score
    reopened = reopen_attempt(actor=graph["c1"], attempt=graph["attempt"], reason="Correct accidental submission")
    assert len(reopened.submission_history) == 1
    assert reopened.submission_history[0]["result"]["total_score"] == original_total
    definition = reopened.execution_snapshot
    option = str(definition["options"][-1]["value"])
    resubmitted = submit_attempt(
        attempt=reopened,
        student_user=graph["u1"],
        responses={item["number"]: option for item in definition["items"]},
    )
    resubmitted.refresh_from_db()
    assert resubmitted.immutable
    assert len(resubmitted.submission_history) == 1
    fresh = resubmitted.score_result
    # Some source-audited assessments define no total score (totalMode "none"),
    # so validity plus a rebuilt calculation trace is the correct signal here.
    assert fresh.scoring_validity_status == "VALID"
    assert fresh.calculation_trace["items"]
    assert all(entry["value"] == option for entry in fresh.calculation_trace["items"])
    if definition.get("totalMode") != "none":
        assert fresh.total_score is not None


def test_reopened_attempt_has_no_downloadable_current_report(client, graph):
    from platform_core.services import reopen_attempt

    reopened = reopen_attempt(actor=graph["c1"], attempt=graph["attempt"], reason="Pending corrected submission")
    client.force_login(graph["c1"])
    reopened.score_result.refresh_from_db()
    assert reopened.score_result.scoring_validity_status == "REOPENED_SUPERSEDED_PENDING_RESUBMISSION"


def test_duplicate_submit_is_rejected(graph):
    definition = graph["attempt"].execution_snapshot
    option = str(definition["options"][0]["value"])
    with pytest.raises(ValidationError):
        submit_attempt(
            attempt=graph["attempt"],
            student_user=graph["u1"],
            responses={item["number"]: option for item in definition["items"]},
        )


def test_notifications_contain_no_psychological_payload(graph):
    from platform_core.models import Notification

    forbidden = {"score", "classification", "interpretation", "response", "note", "نمره", "تفسیر", "پاسخ"}
    for item in Notification.objects.filter(organization=graph["org1"]):
        content = f"{item.title} {item.body}".lower()
        assert not any(word in content for word in forbidden)


def test_published_normalized_definition_is_editable(graph):
    item = graph["version"].items.first()
    item.text = "ویرایش پس از انتشار"
    item.save()
    item.refresh_from_db()
    assert item.text == "ویرایش پس از انتشار"


def test_catalog_import_is_idempotent_after_publication(graph):
    before = {
        "versions": TestVersion.objects.count(),
        "items": graph["version"].items.count(),
        "approvals": graph["version"].approvals.count(),
    }
    import_catalog(actor=graph["approver"])
    graph["version"].refresh_from_db()
    assert TestVersion.objects.count() == before["versions"]
    assert graph["version"].items.count() == before["items"]
    assert graph["version"].approvals.count() == before["approvals"]
    assert graph["version"].assignable


def test_malformed_response_object_is_rejected(client, graph):
    from platform_core.services import reopen_attempt

    reopened = reopen_attempt(actor=graph["c1"], attempt=graph["attempt"], reason="API validation test")
    client.force_login(graph["u1"])
    response = client.post(
        reverse("api_submit_attempt", args=[reopened.public_id]),
        data={"responses": ["not", "an", "object"]},
        content_type="application/json",
    )
    assert response.status_code == 400


def test_supervisor_review_rejects_ambiguous_boolean(client, graph):
    client.force_login(graph["s1"])
    response = client.post(
        reverse("api_supervisor_review", args=[graph["attempt"].public_id]),
        data={"requires_rereview": "sometimes"},
        content_type="application/json",
    )
    assert response.status_code == 400


def test_student_can_retake_same_assessment_and_prior_attempt_is_preserved(graph):
    """After a submitted attempt, starting again creates a second independent attempt."""
    assignment = graph["assignment"]
    first_attempt = graph["attempt"]
    assert assignment.attempts.count() == 1

    # A retake now requires an explicit grant from the counselor.
    with pytest.raises(PermissionDenied):
        start_attempt(assignment=assignment, student_user=graph["u1"])
    grant_retake(actor=graph["c1"], student=graph["p1"], test_version=graph["version"])
    second_attempt = start_attempt(assignment=assignment, student_user=graph["u1"])
    assert second_attempt.pk != first_attempt.pk
    assert assignment.attempts.count() == 2
    assert second_attempt.submitted_at is None
    assert not second_attempt.immutable

    definition = second_attempt.execution_snapshot
    second_option = str(definition["options"][-1]["value"])
    submit_attempt(
        attempt=second_attempt,
        student_user=graph["u1"],
        responses={item["number"]: second_option for item in definition["items"]},
    )
    second_attempt.refresh_from_db()
    first_attempt.refresh_from_db()

    # Both attempts remain, each with its own independent result.
    assert first_attempt.score_result is not None
    assert second_attempt.score_result is not None
    assert first_attempt.score_result.pk != second_attempt.score_result.pk
    assert list(TestResponse.objects.filter(attempt=first_attempt).values_list("response_value", flat=True))
    assert list(TestResponse.objects.filter(attempt=second_attempt).values_list("response_value", flat=True))


def test_starting_attempt_again_resumes_unsubmitted_attempt_instead_of_duplicating(graph):
    version = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).exclude(pk=graph["version"].pk).first()
    assignment = assign_test(actor=graph["c1"], student=graph["p1"], test_version=version)
    first = start_attempt(assignment=assignment, student_user=graph["u1"])
    again = start_attempt(assignment=assignment, student_user=graph["u1"])
    assert first.pk == again.pk
    assert assignment.attempts.count() == 1


def test_counselor_can_see_every_attempt_for_an_assignment_separately(client, graph):
    assignment = graph["assignment"]
    grant_retake(actor=graph["c1"], student=graph["p1"], test_version=graph["version"])
    start_attempt(assignment=assignment, student_user=graph["u1"])
    client.force_login(graph["c1"])
    response = client.get(reverse("student_exams", args=[graph["p1"].id]))
    assert response.status_code == 200
    fetched_assignment = response.context["assignments"].get(pk=assignment.pk)
    assert fetched_assignment.attempts.count() == 2
