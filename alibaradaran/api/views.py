from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from platform_core.audit import audit, security_event
from platform_core.models import StudentProfile, TestAssignment, TestAttempt, User
from platform_core.permissions import attempt_scope_for
from platform_core.services import (
    autosave_responses, cancel_assignment, disable_user, reopen_attempt,
    start_attempt, submit_attempt, supervisor_review_attempt, transfer_student,
)
from .serializers import AssignmentSerializer, ProfessionalAttemptSerializer, StudentAttemptReceiptSerializer


def _strict_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no", ""}:
            return False
    if isinstance(value, int) and value in {0, 1}:
        return bool(value)
    raise ValidationError("Boolean value is invalid")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response({"public_id": str(request.user.public_id), "name": request.user.name, "email": request.user.email, "role": request.user.role})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def student_assignments(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied("Access denied")
    qs = TestAssignment.objects.filter(student__user=request.user).exclude(status__in=[TestAssignment.Status.CANCELLED, TestAssignment.Status.ARCHIVED]).select_related("test_version__test").order_by("-assigned_at")
    return Response(AssignmentSerializer(qs, many=True).data)


def _student_attempt(request, public_id):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied("Access denied")
    try:
        attempt = TestAttempt.objects.select_related("assignment__student__user").get(public_id=public_id, assignment__student__user=request.user)
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_STUDENT_ATTEMPT_API")
        raise PermissionDenied("Access denied")
    return attempt


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_assignment(request, public_id):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied("Access denied")
    try:
        assignment = TestAssignment.objects.select_related("student__user", "test_version").get(public_id=public_id, student__user=request.user)
    except TestAssignment.DoesNotExist:
        security_event(request, "IDOR_ASSIGNMENT_API")
        raise PermissionDenied("Access denied")
    try:
        attempt = start_attempt(assignment=assignment, student_user=request.user)
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    definition = attempt.execution_snapshot
    return Response({
        "attempt_public_id": str(attempt.public_id),
        "title": definition.get("title") or assignment.test_version.test.title,
        "instructions": definition.get("instructions", ""),
        "items": [{"number": item["number"], "text": item["text"], "required": item.get("required", True)} for item in definition.get("items", [])],
        "options": [{"value": option["value"], "label": option["label"]} for option in definition.get("options", [])],
    })


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def autosave_attempt(request, public_id):
    attempt = _student_attempt(request, public_id)
    responses = request.data.get("responses", {})
    if not isinstance(responses, dict):
        return Response({"detail": "responses must be an object"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        autosave_responses(attempt=attempt, student_user=request.user, responses={int(key): str(value) for key, value in responses.items()})
    except (ValidationError, ValueError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"saved": True, "saved_at": timezone.now()})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit_attempt_api(request, public_id):
    attempt = _student_attempt(request, public_id)
    responses = request.data.get("responses", {})
    if not isinstance(responses, dict):
        return Response({"detail": "responses must be an object"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        submitted = submit_attempt(attempt=attempt, student_user=request.user, responses={int(key): str(value) for key, value in responses.items()})
    except (ValidationError, ValueError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    # Deliberately return receipt only. Never serialize score/result fields to students.
    return Response(StudentAttemptReceiptSerializer(submitted).data, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def result_detail(request, public_id):
    if request.user.role == User.Role.STUDENT:
        security_event(request, "STUDENT_RESULT_API_DENIED")
        raise PermissionDenied("Access denied")
    try:
        attempt = attempt_scope_for(request.user, include_result_content=True).prefetch_related("responses", "score_result__subscale_results").get(public_id=public_id)
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_RESULT_API")
        raise PermissionDenied("Access denied")
    audit(request, "result.api_view", "TestAttempt", attempt)
    return Response(ProfessionalAttemptSerializer(attempt).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def report_metadata(request, public_id):
    if request.user.role == User.Role.STUDENT:
        security_event(request, "STUDENT_REPORT_METADATA_DENIED")
        raise PermissionDenied("Access denied")
    try:
        attempt = attempt_scope_for(request.user, include_result_content=True).select_related(
            "assignment__student__user", "assignment__test_version__test", "score_result"
        ).get(public_id=public_id)
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_REPORT_METADATA")
        raise PermissionDenied("Access denied")
    result = getattr(attempt, "score_result", None)
    if result is None or not attempt.immutable:
        return Response({"detail": "Report is not ready"}, status=409)
    audit(request, "report.metadata_view", "TestAttempt", attempt)
    return Response({
        "report_public_id": str(attempt.public_id),
        "attempt_public_id": str(attempt.public_id),
        "test_version": attempt.assignment.test_version.version,
        "scoring_version_id": attempt.scoring_version_id_snapshot,
        "ready": True,
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_assignment_api(request, public_id):
    try:
        assignment = TestAssignment.objects.select_related("student").get(public_id=public_id)
        cancelled = cancel_assignment(actor=request.user, assignment=assignment, reason=str(request.data.get("reason", "")))
    except TestAssignment.DoesNotExist:
        security_event(request, "IDOR_ASSIGNMENT_CANCEL")
        raise PermissionDenied("Access denied")
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response({"public_id": str(cancelled.public_id), "status": cancelled.status})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reopen_attempt_api(request, public_id):
    try:
        attempt = TestAttempt.objects.get(public_id=public_id)
        reopened = reopen_attempt(actor=request.user, attempt=attempt, reason=str(request.data.get("reason", "")))
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_ATTEMPT_REOPEN")
        raise PermissionDenied("Access denied")
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response({"public_id": str(reopened.public_id), "status": reopened.status, "reopened_at": reopened.reopened_at})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def supervisor_review_api(request, public_id):
    try:
        attempt = TestAttempt.objects.get(public_id=public_id)
        review = supervisor_review_attempt(
            attempt=attempt,
            supervisor=request.user,
            note=str(request.data.get("note", "")),
            requires_rereview=_strict_bool(request.data.get("requires_rereview", False)),
        )
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_SUPERVISOR_REVIEW")
        raise PermissionDenied("Access denied")
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response({"attempt_public_id": str(attempt.public_id), "requires_rereview": review.requires_rereview})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def transfer_student_api(request, public_id):
    try:
        student = StudentProfile.objects.get(public_id=public_id, organization=request.user.organization)
        counselor = User.objects.get(public_id=request.data.get("new_counselor_public_id"), organization=request.user.organization)
        relation = transfer_student(actor=request.user, student=student, new_counselor=counselor, reason=str(request.data.get("reason", "")))
    except (StudentProfile.DoesNotExist, User.DoesNotExist):
        security_event(request, "IDOR_STUDENT_TRANSFER")
        raise PermissionDenied("Access denied")
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response({"relation_public_id": str(relation.public_id), "student_public_id": str(student.public_id)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def disable_user_api(request, public_id):
    try:
        user = User.objects.get(public_id=public_id, organization=request.user.organization)
        disabled = disable_user(actor=request.user, user=user, reason=str(request.data.get("reason", "")))
    except User.DoesNotExist:
        security_event(request, "IDOR_USER_DISABLE")
        raise PermissionDenied("Access denied")
    except ValidationError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response({"public_id": str(disabled.public_id), "is_disabled": disabled.is_disabled})



def openapi_schema(request):
    schema = {
        "openapi": "3.0.3",
        "info": {"title": "Psychometric Platform API", "version": "1.0.0"},
        "servers": [{"url": "/api"}],
        "paths": {
            "/v1/me/": {"get": {"summary": "Current user", "responses": {"200": {"description": "OK"}}}},
            "/v1/student/assignments/": {"get": {"summary": "Student assignments without results", "responses": {"200": {"description": "OK"}, "403": {"description": "Forbidden"}}}},
            "/v1/attempts/{public_id}/autosave/": {"patch": {"summary": "Autosave responses", "responses": {"200": {"description": "Saved"}}}},
            "/v1/attempts/{public_id}/submit/": {"post": {"summary": "Submit and return receipt only", "responses": {"200": {"description": "Receipt"}}}},
            "/v1/results/{public_id}/": {"get": {"summary": "Authorized professional result", "responses": {"200": {"description": "Result"}, "403": {"description": "Student and IDOR deny"}}}},
            "/v1/reports/{public_id}/metadata/": {"get": {"summary": "Authorized report metadata", "responses": {"200": {"description": "Metadata"}, "403": {"description": "Forbidden"}}}},
            "/v1/reports/{public_id}/": {"get": {"summary": "Confidential PDF report", "responses": {"200": {"description": "PDF"}, "403": {"description": "Forbidden"}}}},
            "/v1/assignments/{public_id}/cancel/": {"post": {"summary": "Cancel an unstarted assignment"}},
            "/v1/attempts/{public_id}/reopen/": {"post": {"summary": "Formally reopen a submitted attempt"}},
            "/v1/attempts/{public_id}/supervisor-review/": {"post": {"summary": "Independent supervisor review"}},
            "/v1/admin/students/{public_id}/transfer/": {"post": {"summary": "Transfer a student while preserving history"}},
            "/v1/admin/users/{public_id}/disable/": {"post": {"summary": "Immediately disable an account"}},
        },
    }
    return JsonResponse(schema)
