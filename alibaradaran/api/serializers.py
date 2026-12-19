from rest_framework import serializers
from platform_core.models import TestAssignment, TestAttempt, TestResponse
from scoring import score_bounds


class AssignmentSerializer(serializers.ModelSerializer):
    test_title = serializers.CharField(source="test_version.test.title", read_only=True)
    question_count = serializers.SerializerMethodField()

    safe_status = serializers.SerializerMethodField()

    class Meta:
        model = TestAssignment
        fields = ["public_id", "safe_status", "assigned_at", "deadline", "test_title", "question_count"]

    def get_safe_status(self, obj):
        return {
            TestAssignment.Status.ASSIGNED: "NOT_STARTED",
            TestAssignment.Status.STARTED: "IN_PROGRESS",
            TestAssignment.Status.SUBMITTED: "COMPLETED",
        }.get(obj.status, "NOT_STARTED")

    def get_question_count(self, obj):
        return int(obj.test_version.definition_json.get("itemCount", 0))


class StudentAttemptReceiptSerializer(serializers.ModelSerializer):
    assignment_public_id = serializers.UUIDField(source="assignment.public_id", read_only=True)
    safe_status = serializers.SerializerMethodField()

    class Meta:
        model = TestAttempt
        fields = ["public_id", "assignment_public_id", "safe_status", "submitted_at"]

    def get_safe_status(self, obj):
        return "COMPLETED"


class ResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestResponse
        fields = ["item_number", "response_value", "response_label", "scored_value"]


class ProfessionalAttemptSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="assignment.student.user.name", read_only=True)
    test_title = serializers.SerializerMethodField()
    responses = ResponseSerializer(many=True, read_only=True)
    result = serializers.SerializerMethodField()

    class Meta:
        model = TestAttempt
        fields = ["public_id", "status", "submitted_at", "student_name", "test_title", "result", "responses"]

    def get_test_title(self, obj):
        return obj.execution_snapshot.get("title") or obj.assignment.test_version.test.title

    def get_result(self, obj):
        score = getattr(obj, "score_result", None)
        if score is None:
            return None
        bounds = score_bounds(obj.execution_snapshot) or {}
        subscale_max = bounds.get("subscales", {})
        return {
            "total_score": score.total_score,
            "total_score_max": bounds.get("total"),
            "classification": score.classification,
            "interpretation_text": score.interpretation_text,
            "subscales": [
                {"code": item.code, "name": item.name, "score": item.score, "score_max": subscale_max.get(item.name)}
                for item in score.subscale_results.all()
            ],
            "scoring_validity_status": score.scoring_validity_status,
        }
