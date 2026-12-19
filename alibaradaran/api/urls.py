from django.urls import path
from . import views

urlpatterns = [
    path("schema/", views.openapi_schema, name="openapi_schema"),
    path("v1/me/", views.me, name="api_me"),
    path("v1/student/assignments/", views.student_assignments, name="api_student_assignments"),
    path("v1/student/assignments/<uuid:public_id>/start/", views.start_assignment, name="api_start_assignment"),
    path("v1/attempts/<uuid:public_id>/autosave/", views.autosave_attempt, name="api_autosave_attempt"),
    path("v1/attempts/<uuid:public_id>/submit/", views.submit_attempt_api, name="api_submit_attempt"),
    path("v1/results/<uuid:public_id>/", views.result_detail, name="api_result_detail"),
    path("v1/reports/<uuid:public_id>/metadata/", views.report_metadata, name="api_report_metadata"),
    path("v1/assignments/<uuid:public_id>/cancel/", views.cancel_assignment_api, name="api_cancel_assignment"),
    path("v1/attempts/<uuid:public_id>/reopen/", views.reopen_attempt_api, name="api_reopen_attempt"),
    path("v1/attempts/<uuid:public_id>/supervisor-review/", views.supervisor_review_api, name="api_supervisor_review"),
    path("v1/admin/students/<uuid:public_id>/transfer/", views.transfer_student_api, name="api_transfer_student"),
    path("v1/admin/users/<uuid:public_id>/disable/", views.disable_user_api, name="api_disable_user"),
]
