import pytest
from django.test import Client

from platform_core.models import User


@pytest.mark.django_db
def test_root_shows_landing_for_visitors():
    r = Client().get("/")
    assert r.status_code == 200
    html = r.content.decode()
    assert 'id="main"' in html and 'href="/login"' in html
    assert "landing.css" in html and "landing.js" in html
    # CSP صفحه inline style/script را می‌بندد؛ نباید چیزی از آن‌ها در قالب باشد
    assert "<style" not in html
    assert ' style="' not in html
    assert "<script>" not in html.replace('<script type="application/ld+json">', "")
    assert r.headers.get("X-Robots-Tag") is None


@pytest.mark.django_db
def test_root_still_redirects_logged_in_users():
    u = User.objects.create_user(email="s@example.com", password="Passw0rd!x", name="S", role=User.Role.SUPERVISOR) if hasattr(User.objects, "create_user") else None
    if u is None:
        pytest.skip("no create_user")
    c = Client()
    c.force_login(u)
    r = c.get("/")
    assert r.status_code == 302 and r.url == "/home"


@pytest.mark.django_db
def test_login_page_still_ok_and_canonical():
    r = Client().get("/login")
    assert r.status_code == 200
    assert 'rel="canonical" href="http://testserver/login"' in r.content.decode()


@pytest.mark.django_db
def test_header_and_footer_text_match_landing_on_inner_pages():
    # 2026-10-10: landing (and the shared footer) now say «مؤسسه آموزشی برادران»;
    # the inner-page headers were updated to the same brand text as well.
    brands = {"/": "نمایندگی ماز اصفهان | مؤسسه آموزشی برادران", "/login": "نمایندگی ماز اصفهان | مؤسسه آموزشی برادران"}
    for url, brand in brands.items():
        html = Client().get(url).content.decode()
        assert brand in html
        assert 'class="site-foot"' in html
        # 2026-11-23: فوتر فقط کانال‌های ارتباطی را نشان می‌دهد.
        assert "sf-channels" in html
        assert "@baradaran_math" not in html and "baradaran_math" in html
        assert "t.me/Drbaradaraan" in html and "aparat.com/dralibaradaran" in html
        assert "site_footer.css" in html


@pytest.mark.django_db
def test_landing_marquee_lists_every_counselor():
    from webui.landing_data import COUNSELORS
    html = Client().get("/").content.decode()
    assert html.count('class="lp-tm ') == 2 * len(COUNSELORS)  # هر ردیف دو نسخه برای حلقه بی‌پایان
    assert 'id="team-marq"' in html and 'id="team-toggle"' in html


def test_old_system_name_removed_from_templates_and_manifest():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    old = "سامانه ارزیابی روان‌شناختی"
    for path in list((root / "webui/templates/webui").glob("*.html")) + [root / "static/site.webmanifest"]:
        assert old not in path.read_text(encoding="utf-8"), path


@pytest.mark.django_db
def test_landing_seo_title_and_keywords():
    html = Client().get("/").content.decode()
    title = html.split("<title>")[1].split("</title>")[0]
    assert "نمایندگی ماز اصفهان" in title and "مؤسسه آموزشی برادران" in title
    assert "<h1" in html and "ماز اصفهان" in html.split("<h1")[1].split("</h1>")[0]
    assert "EducationalOrganization" in html and "hreflang" in html
    login = Client().get("/login").content.decode()
    assert 'name="robots" content="noindex, follow"' in login
    assert "/login" not in Client().get("/sitemap.xml").content.decode()


@pytest.mark.django_db
def test_seo_sitemap_has_images_and_public_pages():
    r = Client().get("/sitemap.xml")
    xml = r.content.decode()
    assert r.status_code == 200 and r.headers.get("X-Robots-Tag") is None
    assert "<loc>http://testserver/</loc>" in xml
    assert "image:image" in xml and "baradaran-academy-counselor-01.webp" in xml
    assert "/workshop" not in xml and "/login" not in xml


@pytest.mark.django_db
def test_seo_robots_points_to_sitemap_and_blocks_private():
    r = Client().get("/robots.txt")
    txt = r.content.decode()
    assert "Sitemap: http://testserver/sitemap.xml" in txt
    assert "Disallow: /counselor" in txt
    assert "Disallow: /static" not in txt  # عکس‌ها باید قابل خزش بمانند
    assert r.headers.get("X-Robots-Tag") is None


@pytest.mark.django_db
def test_seo_landing_brand_keywords_and_image_alts():
    import json
    import re
    html = Client().get("/").content.decode()
    for kw in ("آکادمی برادران", "موسسه آموزشی برادران", "مؤسسه آموزشی برادران", "نمایندگی ماز اصفهان"):
        assert kw in html, kw
    assert 'content="summary_large_image"' in html and "baradaran-academy-og.jpg" in html
    # هیچ عکس محتوایی (مشاور/هیرو/لوگو) نباید alt خالی داشته باشد؛ فقط نسخه تکراری aria-hidden و آواتارهای تزئینی
    assert "ali-baradaran-cutout.webp" in html
    hero = re.search(r'<img class="lp-hero-img[^"]*"[^>]*alt="([^"]+)"', html)
    assert hero and "آکادمی برادران" in hero.group(1)
    assert html.count("مؤسسه آموزشی برادران (آکادمی برادران) اصفهان") >= 29
    ld = html.split('<script type="application/ld+json">')[1].split("</script>")[0]
    graph = json.loads(ld)["@graph"]
    types = {t for n in graph for t in (n["@type"] if isinstance(n["@type"], list) else [n["@type"]])}
    assert {"EducationalOrganization", "WebSite", "WebPage", "Person", "ImageObject", "FAQPage"} <= types


@pytest.mark.django_db
def test_seo_site_url_setting_overrides_host(settings):
    settings.SITE_URL = "https://example.ir"
    html = Client().get("/").content.decode()
    assert 'rel="canonical" href="https://example.ir/"' in html
    assert "https://example.ir/static/img/baradaran-academy-og.jpg" in html
    assert "Sitemap: https://example.ir/sitemap.xml" in Client().get("/robots.txt").content.decode()


@pytest.mark.django_db
def test_seo_landing_targets_and_login_uses_site_url(settings):
    import json
    import re
    settings.SITE_URL = "http://dralibaradaran.ir"
    html = Client().get("/").content.decode()
    title = html.split("<title>")[1].split("</title>")[0]
    assert "مؤسسه آموزشی برادران اصفهان" in title and "مشاوره تحصیلی در اصفهان" in title
    assert 'rel="canonical" href="http://dralibaradaran.ir/"' in html
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        json.loads(block)
    login = Client().get("/login").content.decode()
    assert 'rel="canonical" href="http://dralibaradaran.ir/login"' in login


def _seminar(title, days, status="published", poster=""):
    import datetime
    from platform_core.models import Organization, Seminar
    org, _ = Organization.objects.get_or_create(slug="o", defaults={"name": "o"})
    u, _ = User.objects.get_or_create(email="sem@x.ir", defaults={"name": "s", "role": User.Role.TECH_ADMIN, "organization": org})
    return Seminar.objects.create(
        title=title, description="توضیح سمینار", speaker="مدرس", grades="دهم,یازدهم",
        event_date=datetime.date.today() + datetime.timedelta(days=days),
        start_time=datetime.time(15, 0), end_time=datetime.time(17, 0), location="اصفهان",
        status=status, created_by=u, poster=poster)


@pytest.mark.django_db
def test_landing_without_seminar_shows_no_banner_and_no_workshop_links():
    html = Client().get("/").content.decode()
    # با نبودن سمینار، هیچ پیام یا بنری روی صفحهٔ معرفی نمایش داده نمی‌شود
    assert "سمیناری فعلاً اضافه نشده است" not in html
    assert 'class="lp-announce"' not in html
    assert "سمینار جدید اضافه شد" not in html
    assert "ورکشاپ" not in html and 'href="/workshop"' not in html


@pytest.mark.django_db
def test_landing_lists_published_seminars_without_time_limit():
    _seminar("سمینار منتشر", 3)
    _seminar("سمینار پیش‌نویس", 3, status="draft")
    _seminar("سمینار گذشته", -5)
    html = Client().get("/").content.decode()
    assert "سمینار منتشر" in html
    assert "سمینار پیش‌نویس" not in html
    assert "سمینار گذشته" in html  # محدودیت زمانی نداریم؛ سمینار گذشته هم تا وقتی منتشر است دیده می‌شود
    assert "سمیناری فعلاً اضافه نشده است" not in html
    assert 'class="lp-announce"' in html and "تازه اضافه شد" in html and "سمینار جدید اضافه شد" not in html
    assert ' style="' not in html


@pytest.mark.django_db
def test_published_poster_is_public_draft_poster_is_not(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    (tmp_path / "seminars").mkdir()
    (tmp_path / "seminars" / "a.jpg").write_bytes(b"\xff\xd8\xff")
    pub = _seminar("p", 2, poster="a.jpg")
    draft = _seminar("d", 2, status="draft", poster="a.jpg")
    assert Client().get(f"/seminars/{pub.id}/poster").status_code == 200
    assert Client().get(f"/seminars/{draft.id}/poster").status_code == 404
