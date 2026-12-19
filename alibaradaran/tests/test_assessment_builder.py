import pytest
from django.urls import reverse

from platform_core.models import Organization, Test, TestVersion, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def builder_users():
    org = Organization.objects.create(name="Builder Org", slug="builder-org")
    tech = User.objects.create_user(
        email="tech-builder@test.local",
        password="StrongPass123!",
        name="Tech Builder",
        role=User.Role.TECH_ADMIN,
        organization=org,
    )
    approver = User.objects.create_user(
        email="approver-builder@test.local",
        password="StrongPass123!",
        name="Approver Builder",
        role=User.Role.PSYCHOMETRIC_APPROVER,
        organization=org,
    )
    counselor = User.objects.create_user(
        email="counselor-builder@test.local",
        password="StrongPass123!",
        name="Counselor",
        role=User.Role.COUNSELOR,
        organization=org,
    )
    student = User.objects.create_user(
        email="student-builder@test.local",
        password="StrongPass123!",
        name="Student",
        role=User.Role.STUDENT,
        organization=org,
    )
    return org, tech, approver, counselor, student


def _create_draft(client):
    response = client.post(
        reverse("assessment_create"),
        {
            "code": "CUSTOM_TEST",
            "title": "آزمون سفارشی",
            "description": "تعریف آزمایشی",
            "version": "1.0",
            "source_pages": "1-2",
            "instructions": "به همه سؤال‌ها پاسخ دهید.",
            "status": TestVersion.Status.DRAFT,
        },
    )
    assert response.status_code == 302
    return TestVersion.objects.get(test__code="CUSTOM_TEST")


def test_only_technical_or_psychometric_roles_can_open_builder(client, builder_users):
    _, tech, approver, counselor, student = builder_users
    for allowed in (tech, approver):
        client.force_login(allowed)
        assert client.get(reverse("assessment_create")).status_code == 200
    for denied in (counselor, student):
        client.force_login(denied)
        assert client.get(reverse("assessment_create")).status_code == 403


def test_create_page_builds_draft_and_default_option_set(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    version = _create_draft(client)
    assert version.status == TestVersion.Status.DRAFT
    assert version.option_sets.filter(name="default").exists()
    assert version.definition_json["publicationEligible"] is False
    assert version.definition_json["scoringEnabled"] is False


def test_builder_adds_options_items_rules_and_updates_hashes(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    version = _create_draft(client)
    original_hash = version.definition_hash

    for payload in (
        {"action": "add_option", "value": "1", "label": "کم", "score": 1, "order": 1},
        {"action": "add_option", "value": "2", "label": "زیاد", "score": 2, "order": 2},
        {"action": "add_item", "number": 1, "text": "نمونه سؤال", "required": "on", "is_reverse": "on", "source_page": "2"},
        {"action": "add_rule", "rule_id": "R1", "text": "سؤال اول به صورت معکوس نمره‌گذاری می‌شود.", "source_page": "2"},
    ):
        response = client.post(reverse("assessment_builder", args=[version.id]), payload)
        assert response.status_code == 302

    version.refresh_from_db()
    assert version.definition_hash != original_hash
    assert version.definition_json["itemCount"] == 1
    assert version.definition_json["reverseItems"] == [1]
    assert version.definition_json["options"] == [
        {"value": "1", "label": "کم", "score": 1},
        {"value": "2", "label": "زیاد", "score": 2},
    ]
    assert version.definition_json["rules"][0]["id"] == "R1"


def test_builder_rejects_overlapping_interpretation_bands(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    version = _create_draft(client)
    url = reverse("assessment_builder", args=[version.id])
    first = client.post(url, {"action": "add_band", "min_score": 0, "max_score_exclusive": 10, "label": "کم", "text": "", "source_page": "3"})
    assert first.status_code == 302
    second = client.post(url, {"action": "add_band", "min_score": 9, "max_score_exclusive": 20, "label": "متوسط", "text": "", "source_page": "3"})
    assert second.status_code == 200
    assert version.interpretation_bands.count() == 1


def test_published_version_stays_editable_in_builder(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    test = Test.objects.create(code="LIVE_TEST", title="نسخه منتشرشده", created_by=tech)
    version = TestVersion.objects.create(
        test=test,
        version="1.0",
        status=TestVersion.Status.DRAFT,
        definition_json={},
        definition_hash="a" * 64,
        scoring_hash="b" * 64,
        created_by=tech,
    )
    TestVersion.objects.filter(pk=version.pk).update(status=TestVersion.Status.PUBLISHED)
    response = client.post(
        reverse("assessment_builder", args=[version.id]),
        {"action": "add_item", "number": 1, "text": "سؤال جدید پس از انتشار", "required": "on", "source_page": "1"},
    )
    assert response.status_code == 302
    assert version.items.count() == 1


def test_published_version_can_be_deleted_without_history(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    test = Test.objects.create(code="DELETABLE_TEST", title="نسخه حذف‌شدنی", created_by=tech)
    version = TestVersion.objects.create(
        test=test,
        version="1.0",
        status=TestVersion.Status.DRAFT,
        definition_json={},
        definition_hash="a" * 64,
        scoring_hash="b" * 64,
        created_by=tech,
    )
    TestVersion.objects.filter(pk=version.pk).update(status=TestVersion.Status.PUBLISHED)
    response = client.post(reverse("assessment_builder", args=[version.id]), {"action": "delete_version"})
    assert response.status_code == 302
    assert not TestVersion.objects.filter(pk=version.pk).exists()


def test_subscale_item_reverse_scoring_is_independent_per_subscale(client, builder_users):
    """A question linked to two subscales can be reverse-scored in one and
    direct in the other, without touching its global reverse flag."""
    _, tech, *_ = builder_users
    client.force_login(tech)
    version = _create_draft(client)
    url = reverse("assessment_builder", args=[version.id])

    for payload in (
        {"action": "add_option", "value": "1", "label": "کم", "score": 1, "order": 1},
        {"action": "add_option", "value": "2", "label": "زیاد", "score": 2, "order": 2},
        # Question 10's global reverse flag starts ON.
        {"action": "add_item", "number": 10, "text": "سؤال ۱۰", "required": "on", "is_reverse": "on"},
        {"action": "add_subscale", "name": "خرده‌مقیاس یک", "code": "S1"},
        {"action": "add_subscale", "name": "خرده‌مقیاس دو", "code": "S2"},
    ):
        assert client.post(url, payload).status_code == 302

    version.refresh_from_db()
    item = version.items.get(number=10)
    subscale_1 = version.subscales.get(code="S1")
    subscale_2 = version.subscales.get(code="S2")

    for subscale in (subscale_1, subscale_2):
        response = client.post(url, {"action": "link_subscale_item", "subscale": subscale.id, "item": item.id})
        assert response.status_code == 302

    link_1 = subscale_1.item_links.get(item=item)
    link_2 = subscale_2.item_links.get(item=item)

    # Before any override, both links inherit the question's global reverse flag.
    version.refresh_from_db()
    assert set(version.definition_json["subscaleReverseItems"]["خرده‌مقیاس یک"]) == {10}
    assert set(version.definition_json["subscaleReverseItems"]["خرده‌مقیاس دو"]) == {10}

    # Keep subscale 1 reversed explicitly, force subscale 2 to direct.
    assert client.post(url, {"action": "update_subscale_item_weight", "object_id": link_1.id, "weight": 1, "reverse_mode": "reverse"}).status_code == 302
    assert client.post(url, {"action": "update_subscale_item_weight", "object_id": link_2.id, "weight": 1, "reverse_mode": "direct"}).status_code == 302

    link_1.refresh_from_db()
    link_2.refresh_from_db()
    assert link_1.reverse_override is True
    assert link_2.reverse_override is False
    assert link_1.effective_is_reverse is True
    assert link_2.effective_is_reverse is False

    version.refresh_from_db()
    assert version.definition_json["subscaleReverseItems"]["خرده‌مقیاس یک"] == [10]
    assert version.definition_json["subscaleReverseItems"]["خرده‌مقیاس دو"] == []
    # The question's own global flag is untouched by either subscale override.
    assert item.is_reverse is True
    assert version.definition_json["reverseItems"] == [10]

    from scoring import score_assessment
    result = score_assessment(version.definition_json, {10: "1"})
    # raw=1, min=1, max=2 -> reversed score = 1+2-1 = 2, direct score stays 1.
    assert result.subscales["خرده‌مقیاس یک"] == 2
    assert result.subscales["خرده‌مقیاس دو"] == 1

    # Switching a link back to "inherit" resumes following the question's
    # global flag automatically.
    assert client.post(url, {"action": "update_subscale_item_weight", "object_id": link_2.id, "weight": 1, "reverse_mode": "inherit"}).status_code == 302
    link_2.refresh_from_db()
    assert link_2.reverse_override is None
    assert link_2.effective_is_reverse is True


# ───── دسترسی تفویضی «ساخت آزمون روان‌شناختی» ─────
def _grant(client, tech, target, on=True):
    client.force_login(tech)
    data = {"assessment_builder_access": "on"} if on else {}
    return client.post(reverse("admin_user_set_assessment_access", args=[target.id]), data)


def test_admin_grants_and_revokes_assessment_access(client, builder_users):
    _, tech, approver, counselor, student = builder_users
    page = client.get(reverse("admin_users")) if client.force_login(tech) is None else None
    assert "staff-access" in page.content.decode()  # اشارهٔ صفحهٔ کاربران به «مدیریت مشاوران»
    assert "ساخت آزمون روان‌شناختی" in client.get(reverse("staff_access")).content.decode()
    assert _grant(client, tech, counselor).status_code == 302
    client.force_login(counselor)
    assert client.get(reverse("assessment_create")).status_code == 200
    assert client.get(reverse("assessment_library")).status_code == 200
    _grant(client, tech, counselor, on=False)
    client.force_login(counselor)
    assert client.get(reverse("assessment_create")).status_code == 403
    assert client.get(reverse("assessment_library")).status_code == 403


def test_only_tech_admin_can_grant_and_only_to_staff(client, builder_users):
    _, tech, approver, counselor, student = builder_users
    client.force_login(counselor)
    assert client.post(reverse("admin_user_set_assessment_access", args=[counselor.id]), {"assessment_builder_access": "on"}).status_code == 403
    assert _grant(client, tech, student).status_code == 404  # دانش‌آموز قابل دادن دسترسی نیست


def test_delegated_counselor_builds_only_own_tests_and_publishes_directly(client, builder_users):
    _, tech, approver, counselor, student = builder_users
    client.force_login(tech)
    others = _create_draft(client)  # آزمون مدیر فنی
    _grant(client, tech, counselor)
    client.force_login(counselor)
    resp = client.post(reverse("assessment_create"), {
        "code": "MINE_1", "title": "آزمون من", "description": "د", "version": "1.0",
        "source_pages": "", "instructions": "x", "status": TestVersion.Status.DRAFT})
    assert resp.status_code == 302
    mine = TestVersion.objects.get(test__code="MINE_1")
    assert mine.test.created_by_id == counselor.id
    assert client.get(reverse("assessment_builder", args=[mine.id])).status_code == 200
    assert client.get(reverse("assessment_builder", args=[others.id])).status_code == 403  # آزمون دیگران
    lib = client.get(reverse("assessment_library")).content.decode()
    assert "آزمون من" in lib and "آزمون سفارشی" not in lib  # پیش‌نویسِ دیگران دیده نمی‌شود
    # آزمونِ منتشرشدهٔ دیگران در بانک مشترک دیده می‌شود (فقط مشاهده، نه ویرایش)
    client.force_login(tech)
    client.post(reverse("assessment_builder", args=[others.id]), {"action": "apply_option_preset", "preset": "yesno"})
    client.post(reverse("assessment_builder", args=[others.id]), {"action": "bulk_add_items", "bulk_text": "الف\nب"})
    client.post(reverse("assessment_builder", args=[others.id]), {"action": "publish_now"})
    client.force_login(counselor)
    lib = client.get(reverse("assessment_library")).content.decode()
    assert "آزمون سفارشی" in lib
    assert f"/assessment-library/{others.id}/builder" not in lib
    # بدون سؤال/گزینه منتشر نمی‌شود
    r = client.post(reverse("assessment_builder", args=[mine.id]), {"action": "publish_now"})
    assert r.status_code == 200  # خطای اعتبارسنجی نمایش داده می‌شود
    mine.refresh_from_db()
    assert mine.status == TestVersion.Status.DRAFT
    # انتشار مستقیم توسط خود سازنده، بدون تأیید نفر دوم
    url = reverse("assessment_builder", args=[mine.id])
    client.post(url, {"action": "apply_option_preset", "preset": "yesno"})
    client.post(url, {"action": "bulk_add_items", "bulk_text": "یک\nدو"})
    assert client.post(url, {"action": "publish_now"}).status_code == 302
    mine.refresh_from_db()
    assert mine.status == TestVersion.Status.PUBLISHED and mine.assignable
    # دیگران همچنان نمی‌توانند آزمون این مشاور را ویرایش/منتشر کنند
    assert client.post(reverse("assessment_builder", args=[others.id]), {"action": "publish_now"}).status_code == 403
    # ویرایش بعد از انتشار، آزمون را از دسترس خارج نمی‌کند
    client.post(url, {"action": "bulk_add_items", "bulk_text": "سه"})
    mine.refresh_from_db()
    assert mine.status == TestVersion.Status.PUBLISHED and mine.assignable


# ───── سازندهٔ کاربرپسند ─────
def test_create_needs_only_a_title(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    r = client.post(reverse("assessment_create"), {"title": "عادت‌های مطالعه"})
    assert r.status_code == 302
    v = TestVersion.objects.get(test__title="عادت‌های مطالعه")
    assert v.version == "1.0" and v.status == TestVersion.Status.DRAFT and v.test.code.startswith("T")
    r2 = client.post(reverse("assessment_create"), {"title": "دومی"})
    assert Test.objects.count() == 2 and len({t.code for t in Test.objects.all()}) == 2


def test_option_preset_and_bulk_items(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    v = _create_draft(client)
    url = reverse("assessment_builder", args=[v.id])
    page = client.get(url).content.decode()
    assert "مدل آماده" in page and "افزودن چند سؤال با هم" in page
    assert client.post(url, {"action": "apply_option_preset", "preset": "frequency5"}).status_code == 302
    opts = list(v.option_sets.first().options.order_by("order").values_list("label", "score"))
    assert opts == [("هرگز", 1), ("به‌ندرت", 2), ("گاهی", 3), ("اغلب", 4), ("همیشه", 5)]
    client.post(url, {"action": "apply_option_preset", "preset": "yesno"})  # دوباره نباید اضافه شود
    assert v.option_sets.first().options.count() == 5
    r = client.post(url, {"action": "bulk_add_items", "bulk_text": "۱. اولی\n2) دومی\n\nسومی\n", "bulk_required": "on"})
    assert r.status_code == 302
    assert list(v.items.order_by("number").values_list("number", "text")) == [(1, "اولی"), (2, "دومی"), (3, "سومی")]
    client.post(url, {"action": "bulk_add_items", "bulk_text": "چهارمی"})
    assert v.items.order_by("-number").first().number == 4
    client.post(url, {"action": "bulk_add_items", "bulk_text": "   \n"})  # خالی: چیزی اضافه نمی‌شود
    assert v.items.count() == 4


# ───── «مدیریت مشاوران»: همهٔ دسترسی‌ها یک‌جا ─────
def test_staff_access_page_saves_all_permissions_at_once(client, builder_users):
    from platform_core.models import UserProfile
    _, tech, approver, counselor, student = builder_users
    client.force_login(tech)
    page = client.get(reverse("staff_access"))
    assert page.status_code == 200
    html = page.content.decode()
    assert "مدیریت مشاوران" in html and "پنل پیامک" in html and "تأییدکنندهٔ پیامک" in html
    r = client.post(reverse("staff_access_save", args=[counselor.id]), {
        "assessment_builder_access": "on", "seminar_access": "on", "sms_access": "on", "sms_approver": "on", "plan_disabled": "on"})
    assert r.status_code == 302
    extra = UserProfile.objects.get(user=counselor)
    assert extra.assessment_builder_access and extra.seminar_access and extra.sms_access and extra.plan_disabled and extra.panel == "alt"
    # خاموش‌کردن همه
    client.post(reverse("staff_access_save", args=[counselor.id]), {})
    extra.refresh_from_db()
    assert not (extra.assessment_builder_access or extra.seminar_access or extra.sms_access or extra.plan_disabled) and extra.panel == ""
    # دانش‌آموز قابل تنظیم نیست؛ غیرمدیر فنی دسترسی ندارد
    assert client.post(reverse("staff_access_save", args=[student.id]), {"sms_access": "on"}).status_code == 404
    client.force_login(counselor)
    assert client.get(reverse("staff_access")).status_code == 403
    assert client.post(reverse("staff_access_save", args=[counselor.id]), {"sms_access": "on"}).status_code == 403


def test_admin_sidebar_has_the_three_management_sections(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    html = client.get(reverse("assessment_library")).content.decode()
    for label in ("مدیریت آزمون‌های روان‌شناختی", "مدیریت لندینگ", "مدیریت مشاوران"):
        assert label in html
    assert "ایجاد آزمون" in html  # تب ایجاد کنار بانک آزمون
    assert "فرم‌ها و سمینارها" in client.get(reverse("team_manage")).content.decode()  # تب‌های لندینگ


# ───── ساخت یک‌مرحله‌ای آزمون ─────
def test_one_step_create_builds_options_questions_and_publishes(client, builder_users):
    _, tech, *_ = builder_users
    client.force_login(tech)
    page = client.get(reverse("assessment_create")).content.decode()
    assert "دانش‌آموز چطور جواب بدهد" in page and 'name="bulk_text"' in page
    r = client.post(reverse("assessment_create"), {
        "title": "آزمون سریع", "preset": "frequency5", "bulk_text": "۱. اولی\n2) دومی\n\nسومی", "publish": "1"})
    assert r.status_code == 302
    v = TestVersion.objects.get(test__title="آزمون سریع")
    assert v.status == TestVersion.Status.PUBLISHED and v.assignable
    assert v.items.count() == 3 and v.option_sets.first().options.count() == 5
    # فقط ذخیره: پیش‌نویس می‌ماند
    r = client.post(reverse("assessment_create"), {"title": "پیش‌نویس", "preset": "yesno", "bulk_text": "یک"})
    assert TestVersion.objects.get(test__title="پیش‌نویس").status == TestVersion.Status.DRAFT
    # انتشار بدون سؤال: خطا و هیچ آزمونی ساخته نمی‌شود
    r = client.post(reverse("assessment_create"), {"title": "خالی", "publish": "1"})
    assert r.status_code == 200 and not Test.objects.filter(title="خالی").exists()
