import pytest
from django.test import Client
from django.urls import reverse

from platform_core.models import Honoree, User


def _user(role, email):
    return User.objects.create_user(email=email, password="Passw0rd!x", name="T", role=role)


@pytest.mark.django_db
def test_landing_seeds_and_splits_cylinder_and_others():
    html = Client().get("/").content.decode()
    assert Honoree.objects.count() == 182
    assert Honoree.objects.filter(in_cylinder=False).count() == 30
    assert html.count('class="lp-cyl-card ') == 152
    assert "قبولی‌های دیگر" in html


@pytest.mark.django_db
def test_admin_can_add_move_edit_and_delete_honoree():
    c = Client()
    c.force_login(_user(User.Role.TECH_ADMIN, "ta@example.com"))
    assert c.get(reverse("honorees_manage")).status_code == 200
    r = c.post(reverse("honoree_new"), {"name": "تست قبولی", "major": "پزشکی اصفهان", "in_cylinder": "on"})
    assert r.status_code == 302
    h = Honoree.objects.get(name="تست قبولی")
    assert h.in_cylinder
    assert "تست قبولی" in Client().get("/").content.decode()
    c.post(reverse("honoree_toggle", args=[h.id]))
    h.refresh_from_db()
    assert not h.in_cylinder
    c.post(reverse("honoree_edit", args=[h.id]), {"name": "نام جدید", "major": "مهندسی برق تهران"})
    h.refresh_from_db()
    assert h.name == "نام جدید" and not h.in_cylinder
    c.post(reverse("honoree_bulk"), {"bulk": "الف | پزشکی اصفهان\nب | مهندسی مکانیک", "in_cylinder": "on"})
    assert Honoree.objects.filter(name__in=["الف", "ب"]).count() == 2
    c.post(reverse("honoree_delete", args=[h.id]))
    assert not Honoree.objects.filter(pk=h.id).exists()
    assert c.post(reverse("honoree_new"), {"name": ""}).status_code == 200  # خطای اعتبارسنجی


@pytest.mark.django_db
def test_counselor_cannot_manage_honorees():
    c = Client()
    c.force_login(_user(User.Role.COUNSELOR, "co@example.com"))
    assert c.get(reverse("honorees_manage")).status_code == 403
    assert c.post(reverse("honoree_new"), {"name": "x"}).status_code == 403
