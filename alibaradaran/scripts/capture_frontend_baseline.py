#!/usr/bin/env python3
"""Create the immutable frontend baseline from the legacy route/DOM contract.

This script intentionally has no Django dependency and must be run before the
Django rendering layer is introduced. It uses deterministic synthetic content.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from textwrap import dedent

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tests" / "frontend_regression" / "baseline"
DOM = BASE / "dom"
DESKTOP = BASE / "screenshots" / "desktop"
MOBILE = BASE / "screenshots" / "mobile"
CSS = ROOT / "static" / "style.css"

ROUTES = {
    "login": "/login",
    "student": "/student",
    "take_assessment": "/student/assignment/1/take",
    "counselor": "/counselor",
    "student_folder": "/students/1",
    "attempt_detail": "/attempts/1",
    "supervisor": "/supervisor",
    "assessment_library": "/assessment-library",
    "error_403": "/forbidden-baseline",
}


def nav_for(role: str | None) -> str:
    if role == "student":
        return '<a href="/student">آزمون‌های من</a>'
    if role == "counselor":
        return '<a href="/counselor">داشبورد مشاور</a><a href="/assessment-library">بانک آزمون</a>'
    if role == "supervisor":
        return '<a href="/supervisor">داشبورد ناظر</a><a href="/assessment-library">بانک آزمون</a>'
    return ""


def identity(role: str | None) -> tuple[str, str]:
    return {
        "student": ("سارینا کریمی", "دانش‌آموز"),
        "counselor": ("آقای افشاری", "مشاور"),
        "supervisor": ("دکتر رضایی", "مشاور ناظر"),
    }.get(role, ("", ""))


def layout(title: str, body: str, role: str | None = None) -> str:
    userbox = ""
    if role:
        name, role_label = identity(role)
        userbox = dedent(
            f"""
            <div class="userbox"><span>{name}</span><span class="role">{role_label}</span>
            <form method="post" action="/logout"><input type="hidden" name="csrf_token" value="__CSRF__"><button class="link-button" type="submit">خروج</button></form></div>
            """
        ).strip()
    return dedent(
        f"""<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>{title} | آکادمی برادران</title><link rel="stylesheet" href="../../../../static/style.css"></head><body>
        <header class="topbar"><a class="brand" href="/">نمایندگی ماز اصفهان | آکادمی برادران</a><nav>{nav_for(role)}</nav>{userbox}</header>
        <main class="container">{body}</main>
        <footer>نتایج آزمون‌ها فقط در اختیار مشاوران مجاز است و برای دانش‌آموز نمایش داده نمی‌شود.</footer></body></html>"""
    ).strip()


def pages() -> dict[str, str]:
    login = layout(
        "ورود",
        dedent(
            """
            <section class="auth-card"><h1>ورود به سامانه</h1><p class="muted">نسخه اجرایی MVP با سه نقش و کنترل دسترسی مستقل</p>
            <form method="post" action="/login" class="stack">
              <label>ایمیل<input name="email" type="email" required autocomplete="username"></label>
              <label>رمز عبور<input name="password" type="password" required autocomplete="current-password"></label>
              <button class="primary" type="submit">ورود</button>
            </form>
            <div class="demo-box"><strong>حساب‌های نمایشی</strong><div>ناظر: supervisor@example.com</div><div>مشاور: afshari@example.com</div><div>دانش‌آموز: sarina@example.com</div><div>رمز همه: <code>Demo123!</code></div></div></section>
            """
        ).strip(),
    )

    student = layout(
        "آزمون‌های من",
        dedent(
            """
            <div class="page-head"><div><h1>آزمون‌های من</h1><p>آزمون‌های اختصاص‌یافته را تکمیل کنید. نتیجه فقط برای مشاور نمایش داده می‌شود.</p></div></div>
            <div class="notice important">این سامانه تشخیص پزشکی یا روان‌پزشکی ارائه نمی‌کند.</div>
            <div class="grid cards-3"><article class="card"><span class="badge assigned">در انتظار پاسخ</span><h2>پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</h2><p>ارزیابی دو بعد تمرکز ارادی و تمرکز غیرارادی بر اساس دستورالعمل منبع.</p><div class="meta">صفحات منبع: ۱-۲</div><a class="primary button" href="/student/assignment/1/take">شروع آزمون</a></article></div>
            """
        ).strip(),
        "student",
    )

    question = '<fieldset class="question-card"><legend><span>1</span>وقتی می‌بینم در طول یک گفت‌وگو حواسم پرت می‌شود، فوراً توجهم را به گوینده برمی‌گردانم.</legend><div class="options">' + "".join(
        f'<label class="option"><input type="radio" name="q_1" value="{i}" required><span>{label}</span></label>'
        for i, label in enumerate(["کاملاً مخالفم", "مخالفم", "نظری ندارم", "موافقم", "کاملاً موافقم"], 1)
    ) + "</div></fieldset>"
    take = layout(
        "انجام آزمون",
        dedent(
            f"""
            <div class="page-head"><div><div class="eyebrow">آزمون اختصاص‌یافته</div><h1>پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</h1><p>به تمام سؤال‌ها پاسخ دهید.</p></div></div>
            <form method="post" action="/student/assignment/1/take" class="assessment-form"><input type="hidden" name="csrf_token" value="__CSRF__">{question}
            <div class="sticky-actions"><span class="muted">۱ سؤال نمونه از قرارداد پایه</span><button class="primary" type="submit">ثبت نهایی پاسخ‌ها</button></div></form>
            """
        ).strip(),
        "student",
    )

    counselor = layout(
        "داشبورد مشاور",
        dedent(
            """
            <div class="page-head"><div><h1>داشبورد مشاور</h1><p>مدیریت دانش‌آموزان، تخصیص آزمون و بررسی حرفه‌ای نتایج</p></div></div>
            <div class="stats"><div class="stat"><strong>2</strong><span>دانش‌آموز</span></div><div class="stat"><strong>1</strong><span>آزمون در انتظار</span></div><div class="stat"><strong>1</strong><span>آزمون تکمیل‌شده</span></div><div class="stat"><strong>0</strong><span>پرچم Watcher</span></div></div>
            <div class="two-col"><section class="panel"><h2>دانش‌آموزان من</h2><div class="table-wrap"><table><thead><tr><th>نام</th><th>ایمیل</th><th>پرونده</th></tr></thead><tbody><tr><td>سارینا کریمی</td><td>sarina@example.com</td><td><a href="/students/1">مشاهده پرونده</a></td></tr><tr><td>محمد احمدی</td><td>mohammad@example.com</td><td><a href="/students/2">مشاهده پرونده</a></td></tr></tbody></table></div></section>
            <section class="panel"><h2>ایجاد دانش‌آموز</h2><form method="post" action="/counselor/students/create" class="stack"><input type="hidden" name="csrf_token" value="__CSRF__"><label>نام و نام خانوادگی<input name="name" required></label><label>ایمیل ورود<input name="email" type="email" required></label><label>رمز عبور اولیه<input name="password" type="password" minlength="8" required></label><button class="primary" type="submit">ایجاد حساب</button></form></section></div>
            """
        ).strip(),
        "counselor",
    )

    folder = layout(
        "پرونده دانش‌آموز",
        dedent(
            """
            <div class="page-head"><div><div class="eyebrow">پرونده محرمانه دانش‌آموز</div><h1>سارینا کریمی</h1><p>مشاور: آقای افشاری · sarina@example.com</p></div><form method="post" action="/students/1/assign" class="inline-form"><input type="hidden" name="csrf_token" value="__CSRF__"><select name="assessment_id" required><option value="">انتخاب آزمون آماده</option><option value="1">پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</option></select><button class="primary" type="submit">اختصاص آزمون</button></form></div>
            <div class="notice important">این صفحه تاریخچه پرونده را نشان می‌دهد؛ سامانه نمودار تغییر یا پیشرفت روان‌شناختی تولید نمی‌کند.</div>
            <section class="panel"><div class="timeline"><article class="timeline-item"><div class="timeline-dot"></div><div class="timeline-content"><div class="row-between"><div><h3>پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</h3><div class="meta">تخصیص: 2026-08-06</div></div><span class="badge completed">تکمیل‌شده</span></div><div class="result-strip"><span>Watcher: <b class="watcher pass">PASS</b></span><span>تأیید حرفه‌ای: در انتظار</span><a href="/attempts/1">مشاهده تحلیل و پاسخ‌ها</a></div></div></article></div></section>
            """
        ).strip(),
        "counselor",
    )

    attempt = layout(
        "نتیجه و بررسی حرفه‌ای",
        dedent(
            """
            <div class="page-head"><div><div class="eyebrow">پرونده محرمانه</div><h1>نتیجه پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</h1><p>دانش‌آموز: سارینا کریمی</p></div><div class="status-stack"><span class="watcher pass">Watcher: PASS</span><span class="badge completed">تکمیل‌شده</span></div></div>
            <div class="report-grid"><section class="panel"><h2>محاسبه نمره</h2><div class="score-total"><span>نمره کل</span><strong>52</strong></div><div class="dimension-grid"><div class="dimension"><span>تمرکز ارادی</span><strong>32</strong></div><div class="dimension"><span>تمرکز غیرارادی</span><strong>20</strong></div></div><h3>تفسیر مبتنی بر منبع</h3><p>منبع فقط نحوه جمع امتیازهای دو بعد را بیان کرده و نقطه برش ارائه نکرده است.</p></section>
            <section class="panel"><h2>بررسی مشاور</h2><form method="post" action="/attempts/1" class="stack"><input type="hidden" name="csrf_token" value="__CSRF__"><label>یادداشت حرفه‌ای<textarea name="note" rows="6"></textarea></label><label><input type="checkbox" name="approve" value="1"> گزارش بررسی و تأیید شد</label><button class="primary" type="submit">ذخیره بررسی</button></form></section></div>
            <section class="panel"><h2>پاسخ‌های خام</h2><div class="table-wrap"><table><thead><tr><th>سؤال</th><th>پاسخ</th><th>امتیاز</th></tr></thead><tbody><tr><td>۱</td><td>موافقم</td><td>4</td></tr></tbody></table></div></section>
            """
        ).strip(),
        "counselor",
    )

    supervisor = layout(
        "داشبورد مشاور ناظر",
        dedent(
            """
            <div class="page-head"><div><h1>داشبورد مشاور ناظر</h1><p>دید سلسله‌مراتبی روی مشاوران و پرونده دانش‌آموزان زیرمجموعه</p></div></div>
            <div class="two-col supervisor-layout"><section class="panel"><h2>مشاوران زیرمجموعه</h2><details class="counselor-block" open><summary>آقای افشاری <span>۲ دانش‌آموز</span></summary><div class="student-links"><a href="/students/1">سارینا کریمی</a><a href="/students/2">محمد احمدی</a></div></details></section>
            <section class="panel"><h2>ایجاد مشاور</h2><form method="post" action="/supervisor/counselors/create" class="stack"><input type="hidden" name="csrf_token" value="__CSRF__"><label>نام و نام خانوادگی<input name="name" required></label><label>ایمیل ورود<input name="email" type="email" required></label><label>رمز عبور اولیه<input name="password" type="password" minlength="8" required></label><button class="primary" type="submit">ایجاد مشاور</button></form></section></div>
            <section class="panel"><h2>آخرین رخدادهای ممیزی</h2><div class="table-wrap"><table><thead><tr><th>زمان</th><th>کاربر</th><th>عملیات</th><th>موجودیت</th></tr></thead><tbody><tr><td>2026-08-06</td><td>آقای افشاری</td><td>login</td><td>user</td></tr></tbody></table></div></section>
            """
        ).strip(),
        "supervisor",
    )

    library = layout(
        "بانک آزمون",
        dedent(
            """
            <div class="page-head"><div><h1>بانک آزمون‌های انتخاب‌شده</h1><p>آزمون‌های آماده قابل تخصیص هستند؛ موارد پیش‌نویس باید پیش از استفاده حرفه‌ای بازبینی شوند.</p></div></div><div class="grid cards-3">
            <article class="card"><span class="badge ready">آماده اجرا</span><h2>پرسشنامه مهارت تمرکز (سواری، ۱۳۹۴)</h2><p>ارزیابی دو بعد تمرکز ارادی و تمرکز غیرارادی بر اساس دستورالعمل منبع.</p><div class="meta">صفحات منبع: ۱-۲ · نسخه: 1.0</div></article>
            <article class="card"><span class="badge draft">نیازمند ورود و بازبینی</span><h2>تاب‌آوری کانر ـ دیویدسون</h2><p>این آزمون هنوز نیازمند ورود و بازبینی انسانی است.</p><div class="meta">صفحات منبع: ۷۳-۷۸ · نسخه: draft</div></article></div>
            """
        ).strip(),
        "counselor",
    )

    error = layout("403", '<section class="empty-state"><div class="error-code">403</div><h1>به این پرونده دسترسی ندارید.</h1><a class="primary button" href="/">بازگشت</a></section>', "counselor")
    return {
        "login": login,
        "student": student,
        "take_assessment": take,
        "counselor": counselor,
        "student_folder": folder,
        "attempt_detail": attempt,
        "supervisor": supervisor,
        "assessment_library": library,
        "error_403": error,
    }


def normalize(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return soup.prettify(formatter="minimal").replace("__CSRF__", "<CSRF_TOKEN>") + "\n"


def main() -> None:
    for path in (DOM, DESKTOP, MOBILE):
        path.mkdir(parents=True, exist_ok=True)
    result = pages()
    for name, html in result.items():
        (DOM / f"{name}.html").write_text(normalize(html), encoding="utf-8")
        (DOM / f"{name}.raw.html").write_text(html, encoding="utf-8")
    css_hash = hashlib.sha256(CSS.read_bytes()).hexdigest()
    inventory = {
        "captured_at": "2026-08-06T09:13:00+03:30",
        "source_repository": "https://github.com/ParmisVosoughi/psych_assessment_platform",
        "source_branch": "main",
        "css_sha256": css_hash,
        "routes": ROUTES,
        "forms": {
            "login": {"method": "POST", "action": "/login", "fields": ["email", "password"]},
            "logout": {"method": "POST", "action": "/logout", "fields": ["csrf_token"]},
            "take_assessment": {"method": "POST", "action": "/student/assignment/<id>/take", "fields": ["csrf_token", "q_<item-id>"]},
            "create_student": {"method": "POST", "action": "/counselor/students/create", "fields": ["csrf_token", "name", "email", "password"]},
            "create_counselor": {"method": "POST", "action": "/supervisor/counselors/create", "fields": ["csrf_token", "name", "email", "password"]},
            "assign": {"method": "POST", "action": "/students/<id>/assign", "fields": ["csrf_token", "assessment_id"]},
            "attempt_review": {"method": "POST", "action": "/attempts/<id>", "fields": ["csrf_token", "note", "approve"]},
        },
        "pages": sorted(result),
        "viewports": {"desktop": {"width": 1440, "height": 1000}, "mobile": {"width": 390, "height": 844}},
    }
    (BASE / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (BASE / "css.sha256").write_text(f"{css_hash}  static/style.css\n", encoding="utf-8")
    print(f"Captured {len(result)} DOM baselines; CSS sha256={css_hash}")


if __name__ == "__main__":
    main()
