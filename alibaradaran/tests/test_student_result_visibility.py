"""Students may see results ONLY for HOLLAND_TEST, MBTI and MULTIPLE_INTELLIGENCES.

Every other test stays counselor-only, and the student result API stays closed
for all tests."""
import pytest
from django.urls import reverse
from django.utils import timezone

from platform_core.models import (
    CounselorNote, CounselorStudentRelation, Organization, SecurityEvent, StudentProfile, Test,
    TestVersion, User,
)
from platform_core.permissions import is_student_visible_test_code
from platform_core.services import assign_test, import_catalog

pytestmark = pytest.mark.django_db

ALLOWED = ["HOLLAND_TEST", "MBTI", "MULTIPLE_INTELLIGENCES"]


def _mk_user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    approver = _mk_user(org, "approver@test.local", User.Role.PSYCHOMETRIC_APPROVER, "Approver")
    counselor = _mk_user(org, "c@test.local", User.Role.COUNSELOR, "Counselor")
    u1 = _mk_user(org, "s1@test.local", User.Role.STUDENT, "Student 1")
    u2 = _mk_user(org, "s2@test.local", User.Role.STUDENT, "Student 2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="S1", created_by=counselor)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="S2", created_by=counselor)
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=p1, created_by=counselor)
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=p2, created_by=counselor)
    import_catalog(actor=approver)
    published = list(TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).order_by("test__code"))
    assert len(published) >= 4
    versions = {}
    for code, version in zip(ALLOWED, published[:3]):
        Test.objects.filter(pk=version.test_id).update(code=code, student_can_view_result=True)
        versions[code] = TestVersion.objects.get(pk=version.pk)
    other = published[3]
    return {
        "org": org, "counselor": counselor, "u1": u1, "u2": u2, "p1": p1, "p2": p2,
        "versions": versions, "other": TestVersion.objects.get(pk=other.pk),
    }


def _take_and_submit(client, user, assignment):
    """Real student flow: open the test page, then POST every answer."""
    client.force_login(user)
    take_url = f"/student/assignment/{assignment.id}/take"
    assert client.get(take_url).status_code == 200
    attempt = assignment.attempts.order_by("-id").first()
    definition = attempt.execution_snapshot
    option = str(definition["options"][0]["value"])
    response = client.post(take_url, {f"q_{item['number']}": option for item in definition["items"]})
    attempt.refresh_from_db()
    return response, attempt


@pytest.mark.parametrize("code", ALLOWED)
def test_student_sees_result_for_each_allowed_test(client, world, code):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"][code])
    response, attempt = _take_and_submit(client, world["u1"], assignment)

    # Submitting goes straight to the result page.
    assert response.status_code == 302
    assert response.url == reverse("student_result", args=[attempt.id])

    page = client.get(response.url)
    assert page.status_code == 200
    html = page.content.decode()
    assert "نمره‌های شما" in html
    result = attempt.score_result
    subscales = list(result.subscale_results.all())
    assert subscales or result.total_score is not None  # the page has something real to show
    for subscale in subscales:
        assert subscale.name in html
    if result.total_score is not None:
        assert "نمره کل" in html
    assert page["Cache-Control"] == "no-store, private"

    # Dashboard now offers the link.
    dash = client.get(reverse("student_dashboard")).content.decode()
    assert f"/student/attempts/{attempt.id}/result" in dash


def test_result_page_never_leaks_counselor_only_content(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MBTI"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    CounselorNote.objects.create(attempt=attempt, counselor=world["counselor"], note="SECRET_COUNSELOR_NOTE_XYZ")

    html = client.get(reverse("student_result", args=[attempt.id])).content.decode()
    assert "SECRET_COUNSELOR_NOTE_XYZ" not in html
    assert "Watcher" not in html
    assert "پاسخ‌های خام" not in html
    assert "بررسی مشاور" not in html
    assert "calculation_trace" not in html


def test_other_tests_stay_hidden_from_student(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["other"])
    response, attempt = _take_and_submit(client, world["u1"], assignment)

    # Old behaviour: back to the dashboard, no result link anywhere.
    assert response.status_code == 302
    assert response.url == reverse("student_dashboard")
    dash = client.get(reverse("student_dashboard")).content.decode()
    assert "مشاهده نتیجه" not in dash
    assert f"/student/attempts/{attempt.id}/result" not in dash

    # Direct URL guessing is refused and logged.
    denied = client.get(reverse("student_result", args=[attempt.id]))
    assert denied.status_code == 403
    assert SecurityEvent.objects.filter(actor=world["u1"], event_type="STUDENT_RESULT_DENIED").exists()


def test_student_cannot_open_another_students_result(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["HOLLAND_TEST"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)

    client.force_login(world["u2"])
    response = client.get(reverse("student_result", args=[attempt.id]))
    assert response.status_code == 403
    assert SecurityEvent.objects.filter(actor=world["u2"], event_type="IDOR_ATTEMPT").exists()


def test_non_student_roles_do_not_use_the_student_result_page(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MBTI"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    client.force_login(world["counselor"])
    assert client.get(reverse("student_result", args=[attempt.id])).status_code == 403


def test_student_result_api_stays_closed_even_for_allowed_tests(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MULTIPLE_INTELLIGENCES"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    assert client.get(reverse("api_result_detail", args=[attempt.public_id])).status_code == 403


def test_reopened_attempt_result_is_not_shown(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MBTI"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    attempt.reopened_at = timezone.now()
    attempt.save(update_fields=["reopened_at"])
    response = client.get(reverse("student_result", args=[attempt.id]))
    assert response.status_code == 302
    assert response.url == reverse("student_dashboard")


def test_counselor_still_sees_the_full_result(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MBTI"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    client.force_login(world["counselor"])
    response = client.get(reverse("attempt_detail", args=[attempt.id]))
    assert response.status_code == 200
    assert "نمره" in response.content.decode()


def test_counselor_does_not_see_item_by_item_answers(client, world):
    """The counselor's result page shows only scores/tables -- never the
    student's raw, question-by-question answers."""
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["MBTI"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    client.force_login(world["counselor"])
    html = client.get(reverse("attempt_detail", args=[attempt.id])).content.decode()
    assert "پاسخ‌های خام" not in html
    assert "response_label" not in html


@pytest.mark.parametrize("code,expected", [
    ("HOLLAND_TEST", True), ("MBTI", True), ("MULTIPLE_INTELLIGENCES", True),
    ("mbti", True), ("  Holland_Test ", True),
    ("FOCUS_SAVARI", False), ("MBTI_2", False), ("HOLLAND", False), ("", False), (None, False),
])
def test_code_matching_rule(code, expected):
    assert is_student_visible_test_code(code) is expected


# ---------------------------------------------------------------- Holland table
from webui.holland import HOLLAND_TYPES, dominant_type_keys, match_holland_type  # noqa: E402


def test_holland_table_is_shown_only_for_holland_test(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["HOLLAND_TEST"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    html = client.get(reverse("student_result", args=[attempt.id])).content.decode()

    assert 'class="holland-table"' in html
    assert "holland_table.css" in html
    assert "تیپ‌های شخصیتی هالند" in html
    for holland_type in HOLLAND_TYPES:
        assert holland_type["name"] in html
        assert holland_type["jobs"] in html
        assert holland_type["interests"] in html
        for trait in holland_type["traits"]:
            assert trait in html


@pytest.mark.parametrize("code", ["MBTI", "MULTIPLE_INTELLIGENCES"])
def test_holland_table_is_not_shown_for_other_allowed_tests(client, world, code):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"][code])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    page = client.get(reverse("student_result", args=[attempt.id]))
    html = page.content.decode()
    assert page.status_code == 200
    assert "holland-table" not in html
    assert "holland_table.css" not in html
    assert "اهل کار / واقع‌گرا" not in html


def _rows(**scores):
    return [{"name": name, "score": score} for name, score in scores.items()]


def test_dominant_type_is_detected_from_persian_names():
    rows = [
        {"name": "واقع‌گرا", "score": 5}, {"name": "جستجوگر", "score": 9}, {"name": "ترغیب‌کننده", "score": 3},
        {"name": "اجتماعی", "score": 7}, {"name": "هنری", "score": 2}, {"name": "سازمان‌دهنده", "score": 1},
    ]
    assert dominant_type_keys(rows) == {"I"}


def test_dominant_type_is_detected_from_english_names_and_letters():
    rows = _rows(Realistic=1, Investigative=2, Artistic=9, Social=3, Enterprising=4, Conventional=5)
    assert dominant_type_keys(rows) == {"A"}
    rows = _rows(**{"R": 1, "I": 2, "A": 3, "S": 9, "E": 4, "C": 5})
    assert dominant_type_keys(rows) == {"S"}


def test_ties_are_all_highlighted():
    rows = _rows(R=9, I=9, A=3, S=2, E=4, C=5)
    assert dominant_type_keys(rows) == {"R", "I"}


@pytest.mark.parametrize("rows", [
    [],                                                        # nothing to go on
    _rows(**{"تمرکز ارادی": 30, "تمرکز غیرارادی": 10}),       # not Holland subscales
    _rows(R=5, I=9, A=3, S=2, E=4, Extra=7),                   # one unrecognised name -> never guess
    _rows(R=5, Realistic=9, A=3),                              # same type twice
    _rows(R=5, I=5, A=5, S=5, E=5, C=5),                       # 6-way tie means nothing
])
def test_no_highlight_when_mapping_is_not_certain(rows):
    assert dominant_type_keys(rows) == set()


def test_ambiguous_name_is_not_matched():
    assert match_holland_type("هنری و اجتماعی") is None
    assert match_holland_type("واقع‌گرا") == "R"


# ------------------------------------------- Holland table also for the counselor
def test_holland_table_is_also_shown_to_the_counselor(client, world):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"]["HOLLAND_TEST"])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    student_html = client.get(reverse("student_result", args=[attempt.id])).content.decode()
    assert "تیپ غالب دانش‌آموز" not in student_html  # the student keeps the "you" wording

    client.force_login(world["counselor"])
    html = client.get(reverse("attempt_detail", args=[attempt.id])).content.decode()
    assert 'class="holland-table"' in html and "holland_table.css" in html
    for holland_type in HOLLAND_TYPES:
        assert holland_type["name"] in html and holland_type["jobs"] in html
    assert "آزمون شما دارند" not in html  # counselor wording, not the student's


@pytest.mark.parametrize("code", ["MBTI", "MULTIPLE_INTELLIGENCES"])
def test_holland_table_is_not_shown_to_the_counselor_for_other_tests(client, world, code):
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=world["versions"][code])
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    client.force_login(world["counselor"])
    html = client.get(reverse("attempt_detail", args=[attempt.id])).content.decode()
    assert "holland-table" not in html and "holland_table.css" not in html


# ------------------------------------------------- admin switch (per test)
def _tech_admin(world):
    return _mk_user(world["org"], "tech@test.local", User.Role.TECH_ADMIN, "Tech")


def _builder_metadata_post(version, **overrides):
    data = {
        "action": "update_metadata",
        "title": version.test.title,
        "description": version.test.description,
        "version": version.version,
        "source_pages": version.source_pages,
        "instructions": version.instructions,
        "status": version.status,
    }
    data.update(overrides)
    return data


def test_new_tests_are_hidden_from_students_by_default(client):
    tech = User.objects.create_user(
        email="t2@test.local", password="StrongPass123!", name="T", role=User.Role.TECH_ADMIN,
        organization=Organization.objects.create(name="O2", slug="o2"),
    )
    client.force_login(tech)
    response = client.post(reverse("assessment_create"), {
        "code": "NEW_HIDDEN", "title": "x", "version": "1.0", "status": TestVersion.Status.DRAFT,
    })
    assert response.status_code == 302
    assert Test.objects.get(code="NEW_HIDDEN").student_can_view_result is False


def test_checkbox_on_create_enables_student_result(client):
    tech = User.objects.create_user(
        email="t3@test.local", password="StrongPass123!", name="T", role=User.Role.TECH_ADMIN,
        organization=Organization.objects.create(name="O3", slug="o3"),
    )
    client.force_login(tech)
    client.post(reverse("assessment_create"), {
        "code": "NEW_VISIBLE", "title": "x", "version": "1.0", "status": TestVersion.Status.DRAFT,
        "student_can_view_result": "on",
    })
    assert Test.objects.get(code="NEW_VISIBLE").student_can_view_result is True


def test_admin_toggle_controls_what_student_sees(client, world):
    tech = _tech_admin(world)
    version = world["other"]
    assert version.test.student_can_view_result is False
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=version)
    _, attempt = _take_and_submit(client, world["u1"], assignment)

    # Off: no result page, no link on the dashboard.
    assert client.get(reverse("student_result", args=[attempt.id])).status_code == 403
    assert reverse("student_result", args=[attempt.id]) not in client.get(reverse("student_dashboard")).content.decode()

    # Admin switches it ON in the builder.
    client.force_login(tech)
    builder_url = reverse("assessment_builder", args=[version.id])
    assert client.post(builder_url, _builder_metadata_post(version, student_can_view_result="on")).status_code == 302
    version.test.refresh_from_db()
    assert version.test.student_can_view_result is True

    client.force_login(world["u1"])
    assert client.get(reverse("student_result", args=[attempt.id])).status_code == 200
    assert reverse("student_result", args=[attempt.id]) in client.get(reverse("student_dashboard")).content.decode()

    # Admin switches it OFF again: hidden again, even for an already-submitted attempt.
    client.force_login(tech)
    assert client.post(builder_url, _builder_metadata_post(version)).status_code == 302
    client.force_login(world["u1"])
    assert client.get(reverse("student_result", args=[attempt.id])).status_code == 403


def test_default_tests_can_now_be_hidden_by_admin(client, world):
    version = world["versions"]["MBTI"]
    Test.objects.filter(pk=version.test_id).update(student_can_view_result=False)
    assignment = assign_test(actor=world["counselor"], student=world["p1"], test_version=version)
    _, attempt = _take_and_submit(client, world["u1"], assignment)
    assert client.get(reverse("student_result", args=[attempt.id])).status_code == 403


def test_student_cannot_change_the_switch(client, world):
    version = world["other"]
    client.force_login(world["u1"])
    response = client.post(reverse("assessment_builder", args=[version.id]), _builder_metadata_post(version, student_can_view_result="on"))
    assert response.status_code == 403
    version.test.refresh_from_db()
    assert version.test.student_can_view_result is False
