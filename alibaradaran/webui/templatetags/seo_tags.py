"""برچسب‌های سئو: داده ساخت‌یافته (schema.org) سمینار/همایش و فهرست سمینارها."""
from __future__ import annotations

import json

from django import template
from django.utils.safestring import mark_safe

register = template.Library()
_BRAND = "مؤسسه آموزشی برادران"


def _dump(data: dict) -> str:
    return mark_safe(json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))


def _event(base: str, s, closed: bool = False) -> dict:
    url = f"{base}/seminars/{s.id}/register"
    name = s.title or ("همایش" if s.kind == "conference" else "سمینار")
    ev = {"@type": "Event", "@id": f"{url}#event", "name": name, "url": url, "inLanguage": "fa-IR",
          "description": (s.description or f"{name} در {_BRAND} (آکادمی برادران، نمایندگی ماز اصفهان)")[:300],
          "eventStatus": "https://schema.org/EventScheduled",
          "organizer": {"@type": "EducationalOrganization", "@id": f"{base}/#org", "name": _BRAND, "url": f"{base}/"}}
    if s.event_date:
        t = s.start_time.strftime("%H:%M") if s.start_time else "00:00"
        ev["startDate"] = f"{s.event_date.isoformat()}T{t}:00+03:30"
        if s.end_time:
            ev["endDate"] = f"{s.event_date.isoformat()}T{s.end_time.strftime('%H:%M')}:00+03:30"
    if s.mode == "online":
        ev["eventAttendanceMode"] = "https://schema.org/OnlineEventAttendanceMode"
        ev["location"] = {"@type": "VirtualLocation", "url": url}
    else:
        ev["eventAttendanceMode"] = "https://schema.org/OfflineEventAttendanceMode"
        ev["location"] = {"@type": "Place", "name": s.location or "اصفهان",
                          "address": {"@type": "PostalAddress", "addressLocality": "اصفهان", "addressCountry": "IR",
                                      "streetAddress": s.location or "اصفهان"}}
    if s.speaker:
        ev["performer"] = {"@type": "Person", "name": s.speaker}
    ev["image"] = [f"{base}/seminars/{s.id}/poster"] if s.poster else [f"{base}/static/img/baradaran-academy-og.jpg"]
    price = int(s.fee_amount or 0) * 10 if s.is_paid else 0  # تومان → ریال
    ev["offers"] = {"@type": "Offer", "url": url, "price": str(price), "priceCurrency": "IRR",
                    "availability": "https://schema.org/SoldOut" if closed else "https://schema.org/InStock"}
    return ev


@register.simple_tag
def seminar_jsonld(base: str, seminar, closed: str = ""):
    url = f"{base}/seminars/{seminar.id}/register"
    name = seminar.title or "سمینار"
    crumbs = {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": _BRAND, "item": f"{base}/"},
        {"@type": "ListItem", "position": 2, "name": "سمینارها", "item": f"{base}/seminar"},
        {"@type": "ListItem", "position": 3, "name": name, "item": url}]}
    page = {"@type": "WebPage", "@id": f"{url}#webpage", "url": url, "name": f"ثبت‌نام {name}", "inLanguage": "fa-IR",
            "isPartOf": {"@id": f"{base}/#site"}, "breadcrumb": {"@id": f"{url}#breadcrumb"}, "mainEntity": {"@id": f"{url}#event"}}
    return _dump({"@context": "https://schema.org", "@graph": [page, _event(base, seminar, bool(closed)), crumbs]})


@register.simple_tag
def seminars_jsonld(base: str, seminars):
    url = f"{base}/seminar"
    items = [{"@type": "ListItem", "position": i, "url": f"{base}/seminars/{s.id}/register", "name": s.title or "سمینار"}
             for i, s in enumerate(seminars, 1)]
    graph = [
        {"@type": "CollectionPage", "@id": f"{url}#webpage", "url": url, "name": "سمینارهای پیش‌رو", "inLanguage": "fa-IR",
         "isPartOf": {"@id": f"{base}/#site"}, "about": {"@id": f"{base}/#org"}, "breadcrumb": {"@id": f"{url}#breadcrumb"}},
        {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": _BRAND, "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": "سمینارها", "item": url}]},
    ]
    if items:
        graph.append({"@type": "ItemList", "@id": f"{url}#list", "itemListElement": items})
        graph.extend(_event(base, s, bool(getattr(s, "closed_reason", ""))) for s in seminars[:20])
    return _dump({"@context": "https://schema.org", "@graph": graph})
