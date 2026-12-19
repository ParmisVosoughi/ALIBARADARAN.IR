"""پروفایل من: عکس، نام، اطلاعات تحصیلی، هدف و تغییر رمز."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from PIL import Image

from platform_core.models import (
    AuditEvent, CounselorStudentRelation, Organization, StudentProfile, User, UserProfile,
)
from platform_core.services import delete_user_account
from webui.profile import AVATAR_SIZE, split_name, join_name

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    cache.clear()


def _user(org, email, role, name, password="StrongPass123!"):
    u = User.objects.create_user(email=email, password=password, name=name, role=role, organization=org)
    return u


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    other = Organization.objects.create(name="Other", slug="other")
    counselor = _user(org, "c@t.local", User.Role.COUNSELOR, "مشاور تست")
    stu = _user(org, "s@t.local", User.Role.STUDENT, "امیرحسین رستمی", "1234")
    stu2 = _user(org, "s2@t.local", User.Role.STUDENT, "نیما صادقی", "1234")
    prof = StudentProfile.objects.create(user=stu, organization=org, student_code="1", created_by=counselor)
    StudentProfile.objects.create(user=stu2, organization=org, student_code="2", created_by=counselor)
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=prof, created_by=counselor)
    admin = _user(org, "a@t.local", User.Role.TECH_ADMIN, "مدیر فنی")
    outsider = _user(other, "o@t.local", User.Role.COUNSELOR, "بیرونی")
    return dict(org=org, counselor=counselor, stu=stu, stu2=stu2, prof=prof, admin=admin, outsider=outsider)


def _png(size=(600, 400), color=(200, 30, 30), mode="RGB", fmt="PNG", name="a.png"):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format=fmt)
    ctype = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}[fmt]
    return SimpleUploadedFile(name, buf.getvalue(), content_type=ctype)


def _post(client, **data):
    return client.post("/profile", data)


# ---------------------------------------------------------------- page
@pytest.mark.parametrize("who", ["stu", "counselor", "admin"])
def test_every_role_sees_profile_page_and_nav_link(client, world, who):
    client.force_login(world[who])
    html = client.get("/profile").content.decode()
    assert "پروفایل من" in html and 'href="/profile"' in html
    assert 'name="first_name"' in html and 'name="current_password"' in html


def test_student_only_fields(client, world):
    client.force_login(world["stu"])
    assert 'name="goal"' in client.get("/profile").content.decode()
    client.force_login(world["counselor"])
    html = client.get("/profile").content.decode()
    assert 'name="goal"' not in html and 'name="grade_level"' not in html


def test_login_required(client):
    resp = client.get("/profile")
    assert resp.status_code == 302 and "/login" in resp["Location"]


def test_name_prefill_split():
    assert split_name("امیرحسین رستمی") == ("امیرحسین", "رستمی")
    assert split_name("علی محمد رضایی") == ("علی محمد", "رضایی")
    assert split_name("مریم") == ("مریم", "")
    assert join_name("  علی ", " رضایی  ") == "علی رضایی"


# ---------------------------------------------------------------- info
def test_student_updates_name_school_grade_goal(client, world):
    client.force_login(world["stu"])
    resp = _post(client, action="info", first_name="امیر حسین", last_name="رستمی", grade_level="دوازدهم",
                 school_or_center="دبیرستان فرزانگان", goal="قبولی در پزشکی")
    assert resp.status_code == 302
    world["stu"].refresh_from_db(); world["prof"].refresh_from_db()
    assert world["stu"].name == "امیر حسین رستمی"
    assert world["prof"].grade_level == "دوازدهم" and world["prof"].school_or_center == "دبیرستان فرزانگان"
    assert UserProfile.objects.get(user=world["stu"]).goal == "قبولی در پزشکی"
    assert AuditEvent.objects.filter(action="profile.update", actor=world["stu"]).exists()
    html = client.get("/profile").content.decode()
    assert "قبولی در پزشکی" in html and "دبیرستان فرزانگان" in html


def test_info_validation_keeps_input(client, world):
    client.force_login(world["stu"])
    resp = _post(client, action="info", first_name="", last_name="x", goal="y" * 301)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "نام را وارد کنید" in html and "هدف حداکثر" in html
    world["stu"].refresh_from_db()
    assert world["stu"].name == "امیرحسین رستمی"


def test_non_student_cannot_set_student_fields(client, world):
    client.force_login(world["counselor"])
    _post(client, action="info", first_name="مشاور", last_name="جدید", goal="x", grade_level="دهم")
    world["counselor"].refresh_from_db()
    assert world["counselor"].name == "مشاور جدید"
    assert not UserProfile.objects.filter(user=world["counselor"], goal="x").exists()


def test_email_cannot_be_changed(client, world):
    client.force_login(world["stu"])
    _post(client, action="info", first_name="الف", last_name="ب", email="hacker@x.com")
    world["stu"].refresh_from_db()
    assert world["stu"].email == "s@t.local"


def test_unknown_action_rejected(client, world):
    client.force_login(world["stu"])
    assert _post(client, action="nope").status_code == 403


# ---------------------------------------------------------------- avatar
def test_avatar_upload_is_normalized(client, world, settings):
    client.force_login(world["stu"])
    resp = client.post("/profile", {"action": "avatar", "avatar": _png(mode="RGBA", color=(1, 2, 3, 128))})
    assert resp.status_code == 302
    extra = UserProfile.objects.get(user=world["stu"])
    path = settings.MEDIA_ROOT / "avatars" / extra.avatar
    assert path.is_file()
    with Image.open(path) as img:
        assert img.format == "JPEG" and img.size == (AVATAR_SIZE, AVATAR_SIZE)
    html = client.get("/profile").content.decode()
    assert f"/profile/avatar/{world['stu'].id}?v=" in html


def test_replacing_avatar_deletes_old_file(client, world, settings):
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": _png()})
    first = UserProfile.objects.get(user=world["stu"]).avatar
    client.post("/profile", {"action": "avatar", "avatar": _png(fmt="JPEG", name="b.jpg")})
    second = UserProfile.objects.get(user=world["stu"]).avatar
    assert first != second
    files = list((settings.MEDIA_ROOT / "avatars").iterdir())
    assert [f.name for f in files] == [second]


@pytest.mark.parametrize("payload,name", [
    (b"<?php echo 1; ?>", "shell.png"),
    (b"GIF89a" + b"0" * 50, "x.gif"),
    (b"not an image at all", "a.jpg"),
])
def test_avatar_rejects_non_images(client, world, payload, name):
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": SimpleUploadedFile(name, payload, content_type="image/png")})
    assert not UserProfile.objects.filter(user=world["stu"]).exclude(avatar="").exists()


def test_avatar_rejects_oversize(client, world, monkeypatch):
    import webui.profile as pr
    monkeypatch.setattr(pr, "AVATAR_MAX_BYTES", 100)
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": _png(size=(300, 300))})
    assert not UserProfile.objects.filter(user=world["stu"]).exclude(avatar="").exists()


def test_avatar_served_with_permissions(client, world):
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": _png()})
    url = f"/profile/avatar/{world['stu'].id}"
    resp = client.get(url)
    assert resp.status_code == 200 and resp["Content-Type"] == "image/jpeg"
    assert "private" in resp["Cache-Control"] and resp["X-Content-Type-Options"] == "nosniff"
    client.force_login(world["counselor"]); assert client.get(url).status_code == 200
    client.force_login(world["stu2"]); assert client.get(url).status_code == 404       # other student
    client.force_login(world["outsider"]); assert client.get(url).status_code == 404   # other organization
    client.logout(); assert client.get(url).status_code == 302                         # anonymous


def test_avatar_remove(client, world, settings):
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": _png()})
    _post(client, action="avatar_remove")
    assert not UserProfile.objects.get(user=world["stu"]).avatar
    assert list((settings.MEDIA_ROOT / "avatars").iterdir()) == []
    assert client.get(f"/profile/avatar/{world['stu'].id}").status_code == 404


def test_avatar_shown_in_drawer(client, world):
    client.force_login(world["stu"])
    client.post("/profile", {"action": "avatar", "avatar": _png()})
    assert f'class="drawer-avatar" aria-hidden="true"><img src="/profile/avatar/{world["stu"].id}' in client.get("/home").content.decode()


def test_deleting_account_removes_avatar_file(client, world, settings):
    client.force_login(world["stu2"])
    client.post("/profile", {"action": "avatar", "avatar": _png()})
    assert list((settings.MEDIA_ROOT / "avatars").iterdir())
    delete_user_account(actor=world["admin"], target=world["stu2"])
    assert list((settings.MEDIA_ROOT / "avatars").iterdir()) == []
    assert not UserProfile.objects.filter(user_id=world["stu2"].id).exists()


# ---------------------------------------------------------------- password
def test_password_change_success_keeps_session_and_clears_plain(client, world):
    world["stu"].plain_password = "1234"; world["stu"].save(update_fields=["plain_password"])
    client.force_login(world["stu"])
    resp = _post(client, action="password", current_password="1234", new_password="98765", confirm_password="98765")
    assert resp.status_code == 302
    world["stu"].refresh_from_db()
    assert world["stu"].check_password("98765") and world["stu"].plain_password == ""
    assert client.get("/home").status_code == 200  # still logged in
    assert AuditEvent.objects.filter(action="user.password_changed", actor=world["stu"]).exists()
    client.logout()
    assert client.post("/login", {"email": "s@t.local", "password": "98765"}).status_code == 302


@pytest.mark.parametrize("current,new,confirm,msg", [
    ("wrong", "98765", "98765", "رمز فعلی درست نیست"),
    ("1234", "98765", "00000", "تکرار رمز"),
    ("1234", "123", "123", "حداقل ۴ کاراکتر"),
    ("1234", "1234", "1234", "فرق داشته باشد"),
])
def test_student_password_errors(client, world, current, new, confirm, msg):
    client.force_login(world["stu"])
    resp = _post(client, action="password", current_password=current, new_password=new, confirm_password=confirm)
    assert resp.status_code == 200 and msg in resp.content.decode()
    world["stu"].refresh_from_db()
    assert world["stu"].check_password("1234")


def test_staff_password_also_needs_only_four_characters(client, world):
    client.force_login(world["counselor"])
    resp = _post(client, action="password", current_password="StrongPass123!", new_password="123", confirm_password="123")
    assert resp.status_code == 200 and "حداقل ۴ کاراکتر" in resp.content.decode()
    resp = _post(client, action="password", current_password="StrongPass123!", new_password="1234", confirm_password="1234")
    assert resp.status_code == 302
    world["counselor"].refresh_from_db()
    assert world["counselor"].check_password("1234")


def test_password_change_is_rate_limited(client, world):
    client.force_login(world["stu"])
    for _ in range(5):
        _post(client, action="password", current_password="bad", new_password="98765", confirm_password="98765")
    resp = _post(client, action="password", current_password="1234", new_password="98765", confirm_password="98765")
    assert "تلاش‌های ناموفق" in resp.content.decode()
    world["stu"].refresh_from_db()
    assert world["stu"].check_password("1234")


def test_counselor_sees_student_school_info_in_folder(client, world):
    world["prof"].grade_level = "یازدهم"; world["prof"].school_or_center = "مدرسه نمونه"; world["prof"].save()
    UserProfile.objects.create(user=world["stu"], goal="مهندسی برق شریف")
    client.force_login(world["counselor"])
    html = client.get(f"/students/{world['prof'].id}").content.decode()
    assert "یازدهم" in html and "مدرسه نمونه" in html and "مهندسی برق شریف" in html
