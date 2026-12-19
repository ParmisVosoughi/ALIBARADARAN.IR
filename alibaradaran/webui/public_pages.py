"""صفحه‌های عمومی سئو: درباره، مشاوران، افتخارآفرینان، پرسش‌ها، تماس (بدون نیاز به ورود)."""
from django.conf import settings
from django.http import Http404, HttpRequest
from django.shortcuts import render

from platform_core.context_processors import site_base

from .landing_data import (FOUNDER, HONOR_GROUPS, PUBLIC_NAV, PUBLIC_PAGES_BY_SLUG, landing_context, page_jsonld)


def public_page(request: HttpRequest, slug: str):
    page = PUBLIC_PAGES_BY_SLUG.get(slug)
    if page is None:
        raise Http404
    base = site_base(request)
    ctx = landing_context(base, settings.STATIC_URL)
    groups = []
    if slug == "honorees":
        for key, label, tone in HONOR_GROUPS:
            items = [h for h in ctx["honorees"] if h["g"] == key]
            groups.append({"label": label, "tone": tone, "items": items})
    ctx.update({"page": page, "nav_links": PUBLIC_NAV, "founder_name": FOUNDER, "honor_sections": groups,
                "jsonld": page_jsonld(base, page, settings.STATIC_URL)})
    return render(request, "webui/public_page.html", ctx)
