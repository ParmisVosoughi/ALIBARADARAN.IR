import hashlib
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests" / "frontend_regression" / "baseline"


def test_css_matches_approved_responsive_baseline():
    # 2026-08-09: frontend unfrozen by explicit user request to implement the
    # adaptive responsive transformation (docs/UI_BLOCKERS.md). This test still
    # pins static/style.css to a single approved hash so any *further* drift
    # continues to require a deliberate baseline update, same as before.
    # 2026-08-16: baseline updated for the responsive logo fix (brand-logo clamp
    # sizing) and the admin delete-confirmation dialog styles.
    # 2026-09-28: baseline updated for the docked, collapsible right-side dashboard.
    # 2026-09-28 (2): dashboard layout fix (RTL side bug: content/header no longer
    # sit under the drawer), visible collapse toggle, and a sliding off-canvas
    # drawer on mobile.
    # 2026-09-30: baseline updated for the full colorful UI redesign (pastel tiles,
    # gradient drawer/hero, glass student cards) — explicit user request.
    # 2026-08-15: baseline updated for the approved official-logo integration
    # (brand-logo/auth-logo styles added, unused demo-box styles removed).
    expected = (BASELINE / "css.sha256").read_text().split()[0]
    actual = hashlib.sha256((ROOT / "static" / "style.css").read_bytes()).hexdigest()
    assert actual == expected == "ed35da264dd527be7a6d39e06cc7e0af8a34dbd6699ba7c87697dcce07833703"


def test_baseline_evidence_is_complete():
    pages = json.loads((BASELINE / "inventory.json").read_text(encoding="utf-8"))["pages"]
    for page in pages:
        assert (BASELINE / "dom" / f"{page}.html").exists()
        assert (BASELINE / "dom" / f"{page}.raw.html").exists()
        assert (BASELINE / "screenshots" / "desktop" / f"{page}.png").stat().st_size > 1000
        assert (BASELINE / "screenshots" / "mobile" / f"{page}.png").stat().st_size > 1000


def test_template_forms_keep_legacy_actions_and_fields():
    expected = json.loads((BASELINE / "inventory.json").read_text(encoding="utf-8"))["forms"]
    combined = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "webui/templates/webui").glob("*.html"))
    for contract in expected.values():
        action = contract["action"].replace("<id>", r'[^"]+')
        assert re.search(rf'action="{action}"', combined), contract
        for field in contract["fields"]:
            if field == "q_<item-id>":
                assert 'name="q_{{ item.number }}"' in combined
            else:
                assert f'name="{field}"' in combined


def test_visible_baseline_text_is_retained():
    # 2026-09-29: the "این سامانه تشخیص پزشکی یا روان‌پزشکی ارائه نمی‌کند."
    # disclaimer was removed from every user-facing panel by explicit user
    # request, so it's no longer part of the required baseline text.
    required = [
        # 2026-10-07: متن هدر و فوتر همه صفحه‌ها طبق درخواست کاربر هم‌شکل صفحه معرفی شد
        # (جمله «نتایج آزمون‌ها فقط...» از فوتر حذف شد).
        "نمایندگی ماز اصفهان | مؤسسه آموزشی برادران",
        "تنها مرکز مشاوره بر مبنای آنالیز رفتاری",
        "سامانه نمودار تغییر یا پیشرفت روان‌شناختی تولید نمی‌کند.",
        "بانک آزمون‌های انتخاب‌شده",
    ]
    combined = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "webui/templates/webui").glob("*.html"))
    for text in required:
        assert text in combined
    assert "این سامانه تشخیص پزشکی یا روان‌پزشکی ارائه نمی‌کند." not in combined


def test_no_frontend_framework_or_inline_styles_added():
    # "react" alone is too broad (data-react chips, /react route); look for the framework itself.
    forbidden = ["react-dom", "reactdom", "react.js", "reactjs", "unpkg.com/react", "next.js", "tailwind", "bootstrap", "<style", "style="]
    for path in (ROOT / "webui/templates/webui").glob("*.html"):
        text = path.read_text(encoding="utf-8").lower()
        assert not any(item in text for item in forbidden), path
