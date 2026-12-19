#!/usr/bin/env python3
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tests" / "frontend_regression" / "baseline"
DOM = BASE / "dom"
CSS = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
PAGES = [
    "login", "student", "take_assessment", "counselor", "student_folder",
    "attempt_detail", "supervisor", "assessment_library", "error_403",
]
VIEWPORTS = {
    "desktop": {"width": 1440, "height": 1000},
    "mobile": {"width": 390, "height": 844},
}

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True, args=["--no-sandbox"])
    for label, viewport in VIEWPORTS.items():
        context = browser.new_context(viewport=viewport, device_scale_factor=1)
        page = context.new_page()
        out = BASE / "screenshots" / label
        out.mkdir(parents=True, exist_ok=True)
        for name in PAGES:
            html = (DOM / f"{name}.raw.html").read_text(encoding="utf-8")
            html = html.replace('<link rel="stylesheet" href="../../../../static/style.css">', f"<style>{CSS}</style>")
            page.set_content(html, wait_until="load")
            page.screenshot(path=str(out / f"{name}.png"), full_page=True)
        context.close()
    browser.close()
print("Rendered", len(PAGES) * len(VIEWPORTS), "screenshots")
