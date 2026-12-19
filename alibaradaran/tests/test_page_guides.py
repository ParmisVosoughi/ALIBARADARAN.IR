"""آموزش صفحه‌ها: ساخت/ویرایش توسط مدیر، فیلتر نقش و آدرس، دیده‌شدن و نمایش دوباره."""
import pytest
from django.urls import reverse

from platform_core.models import Organization, PageGuide, PageGuideSeen, User
from webui.guide_views import norm_path, path_matches

pytestmark = pytest.mark.django_db


def _user(org, email, role, name="U"):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def w():
    org = Organization.objects.create(name="Org", slug="org")
    return {
        "admin": _user(org, "admin@t.local", User.Role.TECH_ADMIN, "A"),
        "manager": _user(org, "mgr@t.local", User.Role.SUPERVISOR_MANAGER, "M"),
        "counselor": _user(org, "c@t.local", User.Role.COUNSELOR, "C"),
        "student": _user(org, "09120000001", User.Role.STUDENT, "S"),
    }


def _data(**over):
    data = {"title": "ساخت آزمون", "path": "/counselor/quizzes/upload", "auto_show": "on", "is_active": "on",
            "roles": ["COUNSELOR"], "step_title": ["گام اول", "گام دوم"],
            "step_body": ["فایل را انتخاب کنید.\n- PDF\n- عکس", "روی «ادامه» بزنید."], "step_target": ["#x", ""]}
    data.update(over)
    return data


def test_path_matching():
    assert norm_path("counselor//quizzes/?a=1#h") == "/counselor/quizzes"
    assert norm_path("/") == "/" and norm_path("") == "/"
    assert path_matches("/counselor/quizzes", "/counselor/quizzes/")
    assert not path_matches("/counselor/quizzes", "/counselor/quizzes/new")
    assert path_matches("/counselor/quizzes/upload/*/edit", "/counselor/quizzes/upload/12/edit")
    assert not path_matches("/counselor/quizzes/upload/*/edit", "/counselor/quizzes/upload/12/setup")
    assert path_matches("/a.b/*", "/a.b/x") and not path_matches("/a.b/*", "/aXb/x")  # نقطه معنای خاص ندارد


def test_only_admins_manage_guides(client, w):
    client.force_login(w["counselor"])
    assert client.get("/guides").status_code == 403
    assert client.post("/guides/new", _data()).status_code == 403
    assert PageGuide.objects.count() == 0
    client.force_login(w["student"])
    assert client.get("/guides/new").status_code == 403


@pytest.mark.parametrize("who", ["admin", "manager"])
def test_admin_creates_edits_and_deletes_guide(client, w, who):
    client.force_login(w[who])
    assert client.get("/guides").status_code == 200
    assert client.get("/guides/new").status_code == 200
    r = client.post("/guides/new", _data())
    assert r.status_code == 302
    g = PageGuide.objects.get()
    assert g.roles == ["COUNSELOR"] and g.path == "/counselor/quizzes/upload" and g.version == 1
    assert [s.title for s in g.steps.all()] == ["گام اول", "گام دوم"]
    page = client.get("/guides").content.decode()
    assert "ساخت آزمون" in page and "/counselor/quizzes/upload" in page
    assert client.get(f"/guides/{g.id}/edit").status_code == 200
    # ویرایش: مراحل جایگزین می‌شوند؛ replay نسخه را بالا می‌برد
    r = client.post(f"/guides/{g.id}/edit", _data(title="جدید", step_title=["فقط یکی"], step_body=["متن"], step_target=[""], replay="on"))
    assert r.status_code == 302
    g.refresh_from_db()
    assert g.title == "جدید" and g.version == 2 and g.steps.count() == 1
    client.post(f"/guides/{g.id}/toggle")
    g.refresh_from_db()
    assert g.is_active is False
    client.post(f"/guides/{g.id}/delete")
    assert PageGuide.objects.count() == 0


def test_form_validation(client, w):
    client.force_login(w["admin"])
    for bad in (_data(title=""), _data(path=""), _data(path="/a b"), _data(step_body=["", ""])):
        r = client.post("/guides/new", bad)
        assert r.status_code == 200 and PageGuide.objects.count() == 0
    # نقش نامعتبر نادیده گرفته می‌شود → برای همه
    client.post("/guides/new", _data(roles=["HACKER"]))
    assert PageGuide.objects.get().roles == []


def _make(client, w, **over):
    client.force_login(w["admin"])
    assert client.post("/guides/new", _data(**over)).status_code == 302
    client.logout()
    return PageGuide.objects.order_by("-id").first()


def test_api_filters_by_role_path_and_active(client, w):
    g = _make(client, w)
    url = reverse("guide_api_page")
    client.force_login(w["counselor"])
    data = client.get(url, {"path": "/counselor/quizzes/upload/"}).json()["guides"]
    assert len(data) == 1 and data[0]["seen"] is False and data[0]["auto"] is True
    assert data[0]["steps"][0] == {"title": "گام اول", "body": "فایل را انتخاب کنید.\n- PDF\n- عکس", "target": "#x"}
    assert client.get(url, {"path": "/counselor/quizzes"}).json()["guides"] == []  # صفحهٔ دیگر
    client.force_login(w["student"])
    assert client.get(url, {"path": "/counselor/quizzes/upload"}).json()["guides"] == []  # نقش دیگر
    g.is_active = False
    g.save()
    client.force_login(w["counselor"])
    assert client.get(url, {"path": "/counselor/quizzes/upload"}).json()["guides"] == []


def test_api_requires_login(client, w):
    _make(client, w)
    assert client.get(reverse("guide_api_page"), {"path": "/x"}).status_code in (302, 401, 403)


def test_empty_roles_means_everyone_and_wildcard(client, w):
    _make(client, w, roles=[], path="/counselor/quizzes/upload/*/edit")
    for who in ("counselor", "student"):
        client.force_login(w[who])
        got = client.get(reverse("guide_api_page"), {"path": "/counselor/quizzes/upload/7/edit"}).json()["guides"]
        assert len(got) == 1


def test_seen_and_replay(client, w):
    g = _make(client, w)
    client.force_login(w["counselor"])
    assert client.post(reverse("guide_api_seen", args=[g.id])).json() == {"ok": True}
    assert PageGuideSeen.objects.get(user=w["counselor"], guide=g).version == 1
    got = client.get(reverse("guide_api_page"), {"path": "/counselor/quizzes/upload"}).json()["guides"][0]
    assert got["seen"] is True
    client.post(reverse("guide_api_seen", args=[g.id]))  # دوباره: تکراری ساخته نمی‌شود
    assert PageGuideSeen.objects.count() == 1
    client.force_login(w["admin"])
    assert client.get("/guides").context["rows"][0]["obj"].seen_count == 1
    client.post(f"/guides/{g.id}/replay")
    client.force_login(w["counselor"])
    got = client.get(reverse("guide_api_page"), {"path": "/counselor/quizzes/upload"}).json()["guides"][0]
    assert got["version"] == 2 and got["seen"] is False
    # دانش‌آموز نمی‌تواند راهنمای مخصوص مشاورها را «دیده» ثبت کند
    client.force_login(w["student"])
    assert client.post(reverse("guide_api_seen", args=[g.id])).status_code == 404
