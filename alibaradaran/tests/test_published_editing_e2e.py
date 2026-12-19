"""End-to-end verification that publication is a status, not a lock.

Every action goes through the real admin HTTP views (UI -> view -> service ->
database) and is verified by re-reading the database and the re-rendered page.
"""
import pytest
from django.urls import reverse


from platform_core.models import (
    InterpretationBand, Organization, ScoringRule, StudentProfile, Test,
    TestApproval, TestItem, TestOption, TestOptionSet, TestSubscale,
    TestSubscaleItem, TestVersion, User,
)
from platform_core.services import assign_test, canonical_hash, rebuild_test_version_definition

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user():
    org = Organization.objects.create(name="Org", slug="org-e2e")
    return User.objects.create_user(
        email="tech@test.local", password="StrongPass123!", name="Tech",
        role=User.Role.TECH_ADMIN, organization=org,
    )


@pytest.fixture
def approver(admin_user):
    return User.objects.create_user(
        email="approver-e2e@test.local", password="StrongPass123!", name="Approver",
        role=User.Role.PSYCHOMETRIC_APPROVER, organization=admin_user.organization,
    )


def _build_version(actor) -> TestVersion:
    test = Test.objects.create(code="E2E_TEST", title="آزمون آزمایشی", created_by=actor)
    version = TestVersion.objects.create(
        test=test, version="1.0", status=TestVersion.Status.DRAFT,
        definition_json={}, definition_hash="a" * 64, scoring_hash="b" * 64,
        created_by=actor,
    )
    option_set = TestOptionSet.objects.create(test_version=version, name="default", created_by=actor)
    for order, (value, label, score) in enumerate([("0", "هرگز", 0), ("1", "گاهی", 1), ("2", "همیشه", 2)], 1):
        TestOption.objects.create(option_set=option_set, value=value, label=label, score=score, order=order, created_by=actor)
    for number in (1, 2):
        TestItem.objects.create(
            test_version=version, option_set=option_set, number=number,
            text=f"سؤال {number}", required=True, is_reverse=False, source_page="1", created_by=actor,
        )
    subscale = TestSubscale.objects.create(test_version=version, name="خرده‌مقیاس اول", code="S1", created_by=actor)
    TestSubscaleItem.objects.create(subscale=subscale, item=version.items.first(), weight=1, created_by=actor)
    ScoringRule.objects.create(
        test_version=version, rule_id="R1", rule_type="SOURCE_RULE",
        config={"text": "جمع ساده"}, source_page="2", created_by=actor,
    )
    InterpretationBand.objects.create(
        test_version=version, min_score=0, max_score_exclusive=3, label="کم", text="تفسیر کم",
        source_page="3", created_by=actor,
    )
    rebuild_test_version_definition(test_version=version, actor=actor)
    version.refresh_from_db()
    return version


def _publish(version: TestVersion, approver: User) -> TestVersion:
    version.status = TestVersion.Status.VERIFIED
    version.save(update_fields=["status", "updated_at"])
    TestApproval.objects.create(
        test_version=version, approver=approver, approver_role=approver.role,
        decision="PUBLISHED", description="تأیید", source_reference=version.source_pages,
        assessment_version_hash=version.definition_hash, scoring_rule_hash=version.scoring_hash,
    )
    version.status = TestVersion.Status.PUBLISHED
    version.save(update_fields=["status", "published_at", "updated_at"])
    version.refresh_from_db()
    assert version.status == TestVersion.Status.PUBLISHED
    return version


def _post(client, version, data):
    response = client.post(reverse("assessment_builder", args=[version.id]), data)
    assert response.status_code in (302, 200), response.status_code
    return response


def _assert_hashes_consistent(version: TestVersion):
    version.refresh_from_db()
    assert version.definition_hash == canonical_hash(version.definition_json)
    assert len(version.scoring_hash) == 64


def test_full_published_edit_flow_persists_to_database(client, admin_user, approver):
    version = _build_version(admin_user)
    version = _publish(version, approver)
    before_definition_hash = version.definition_hash
    client.force_login(admin_user)

    # Open the published assessment: it renders and offers edit controls.
    page = client.get(reverse("assessment_builder", args=[version.id]))
    assert page.status_code == 200
    body = page.content.decode()
    assert 'value="update_item"' in body
    assert 'value="update_option"' in body
    assert 'value="update_status"' in body

    # Edit metadata of a published assessment.
    _post(client, version, {
        "action": "update_metadata", "title": "عنوان ویرایش‌شده", "description": "توضیح",
        "version": "1.0", "source_pages": "1-9", "instructions": "راهنما",
        "status": TestVersion.Status.PUBLISHED,
    })
    version.refresh_from_db()
    assert version.test.title == "عنوان ویرایش‌شده"
    assert version.source_pages == "1-9"
    assert version.status == TestVersion.Status.PUBLISHED

    # Edit an existing question.
    item = version.items.order_by("number").first()
    _post(client, version, {
        "action": "update_item", "object_id": item.id, "number": item.number,
        "text": "متن ویرایش‌شده", "source_page": "4", "required": "on", "is_reverse": "on",
    })
    item.refresh_from_db()
    assert item.text == "متن ویرایش‌شده" and item.is_reverse is True

    # Add and delete a question.
    _post(client, version, {"action": "add_item", "number": 3, "text": "سؤال جدید", "required": "on", "source_page": "5"})
    assert version.items.filter(number=3).exists()
    added = version.items.get(number=3)
    _post(client, version, {"action": "delete_item", "object_id": added.id})
    assert not version.items.filter(number=3).exists()

    # Edit, add and delete options.
    option = version.option_sets.first().options.order_by("order").first()
    _post(client, version, {
        "action": "update_option", "object_id": option.id, "value": option.value,
        "label": "برچسب ویرایش‌شده", "score": 0, "order": option.order,
    })
    option.refresh_from_db()
    assert option.label == "برچسب ویرایش‌شده"
    _post(client, version, {"action": "add_option", "value": "3", "label": "خیلی زیاد", "score": 3, "order": 4})
    new_option = version.option_sets.first().options.get(value="3")
    _post(client, version, {"action": "delete_option", "object_id": new_option.id})
    assert not version.option_sets.first().options.filter(value="3").exists()

    # Edit a subscale, its item mapping weight, and relink items.
    subscale = version.subscales.first()
    _post(client, version, {"action": "update_subscale", "object_id": subscale.id, "name": "خرده‌مقیاس ویرایش‌شده", "code": "S1"})
    subscale.refresh_from_db()
    assert subscale.name == "خرده‌مقیاس ویرایش‌شده"
    link = subscale.item_links.first()
    _post(client, version, {"action": "update_subscale_item_weight", "object_id": link.id, "weight": 3})
    link.refresh_from_db()
    assert link.weight == 3
    second_item = version.items.order_by("number").last()
    _post(client, version, {"action": "link_subscale_item", "subscale": subscale.id, "item": second_item.id})
    assert subscale.item_links.count() == 2
    extra_link = subscale.item_links.exclude(pk=link.pk).first()
    _post(client, version, {"action": "unlink_subscale_item", "object_id": extra_link.id})
    assert subscale.item_links.count() == 1

    # Edit scoring rules and interpretation bands.
    rule = version.scoring_rules.first()
    _post(client, version, {"action": "update_rule", "object_id": rule.id, "rule_id": "R1", "text": "قانون ویرایش‌شده", "source_page": "7"})
    rule.refresh_from_db()
    assert rule.config["text"] == "قانون ویرایش‌شده"
    band = version.interpretation_bands.first()
    _post(client, version, {
        "action": "update_band", "object_id": band.id, "min_score": 0,
        "max_score_exclusive": 4, "label": "کم ویرایش‌شده", "text": "تفسیر جدید", "source_page": "8",
    })
    band.refresh_from_db()
    assert band.max_score_exclusive == 4 and band.label == "کم ویرایش‌شده"

    # Edit the analysis settings of a published version.
    _post(client, version, {
        "action": "update_analysis", "total_mode": "sum", "scoring_enabled": "on",
        "publication_eligible": "on", "interpretation_text": "تفسیر کلی",
    })
    version.refresh_from_db()
    assert version.definition_json["scoringEnabled"] is True
    assert version.interpretation_text == "تفسیر کلی"

    # Definition JSON, hashes and metadata stay synchronized after every edit.
    _assert_hashes_consistent(version)
    assert version.definition_hash != before_definition_hash
    assert version.definition_json["title"] == "عنوان ویرایش‌شده"
    numbers = [item["number"] for item in version.definition_json["items"]]
    assert numbers == sorted(numbers)

    # Edits after publication no longer strip assignability: an administrator
    # publish click is the single source of truth, and once a version's
    # status is PUBLISHED it stays assignable through further content edits.
    assert version.assignable

    client.force_login(admin_user)
    _post(client, version, {"action": "update_status", "status": TestVersion.Status.RETIRED})
    version.refresh_from_db()
    assert version.status == TestVersion.Status.RETIRED
    client.force_login(admin_user)
    _post(client, version, {"action": "update_status", "status": TestVersion.Status.PUBLISHED})
    version.refresh_from_db()
    assert version.status == TestVersion.Status.PUBLISHED

    # Persistence survives a fresh page load (refresh).
    reloaded = client.get(reverse("assessment_builder", args=[version.id])).content.decode()
    assert "عنوان ویرایش‌شده" in reloaded
    assert "متن ویرایش‌شده" in reloaded
    assert "برچسب ویرایش‌شده" in reloaded
    assert "خرده‌مقیاس ویرایش‌شده" in reloaded
    assert "قانون ویرایش‌شده" in reloaded
    assert "کم ویرایش‌شده" in reloaded


def test_published_version_without_history_can_be_deleted_from_ui(client, admin_user, approver):
    version = _build_version(admin_user)
    version = _publish(version, approver)
    client.force_login(admin_user)
    response = client.post(reverse("assessment_builder", args=[version.id]), {"action": "delete_version"})
    assert response.status_code == 302
    assert not TestVersion.objects.filter(pk=version.pk).exists()
    assert not TestItem.objects.filter(test_version_id=version.pk).exists()


def test_version_with_student_history_is_protected_from_deletion(client, admin_user, approver):
    version = _build_version(admin_user)
    version = _publish(version, approver)
    org = admin_user.organization
    counselor = User.objects.create_user(email="c-e2e@test.local", password="StrongPass123!", name="C", role=User.Role.COUNSELOR, organization=org)
    student_user = User.objects.create_user(email="s-e2e@test.local", password="StrongPass123!", name="S", role=User.Role.STUDENT, organization=org)
    student = StudentProfile.objects.create(user=student_user, organization=org, student_code="SE2E", created_by=counselor)
    from platform_core.models import CounselorStudentRelation
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=student, created_by=counselor)
    assign_test(actor=counselor, student=student, test_version=version)

    version.refresh_from_db()
    assert version.has_historical_data
    client.force_login(admin_user)
    response = client.post(reverse("assessment_builder", args=[version.id]), {"action": "delete_version"})
    assert response.status_code == 200
    assert TestVersion.objects.filter(pk=version.pk).exists()

    # Editing such a version is still allowed and must not touch student history.
    item = version.items.first()
    _post(client, version, {
        "action": "update_item", "object_id": item.id, "number": item.number,
        "text": "ویرایش با سابقه دانشجویی", "source_page": "1", "required": "on",
    })
    item.refresh_from_db()
    assert item.text == "ویرایش با سابقه دانشجویی"
    assert version.assignments.count() == 1
