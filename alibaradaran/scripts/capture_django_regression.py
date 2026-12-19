#!/usr/bin/env python3
"""Capture post-migration Django DOM/screenshots using the frozen routes.

Run after `python manage.py migrate && python manage.py seed_demo --with-completed`.
The script starts a local Django server, signs in through the real forms, and
stores evidence under tests/frontend_regression/current/.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "frontend_regression" / "current"
BASE_URL = os.getenv("REGRESSION_BASE_URL", "http://127.0.0.1:8011")
CHROMIUM = os.getenv("CHROMIUM_EXECUTABLE", "/usr/bin/chromium")


def normalize(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select('input[name="csrf_token"], input[name="csrfmiddlewaretoken"]'):
        node["value"] = "<CSRF>"
    text = str(soup)
    text = re.sub(r"/student/assignment/\d+/take", "/student/assignment/<id>/take", text)
    text = re.sub(r"/students/\d+", "/students/<id>", text)
    text = re.sub(r"/attempts/\d+", "/attempts/<id>", text)
    text = re.sub(r"\bSTU-\d+\b", "STU-<id>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def login(page, email: str):
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    page.fill('input[name="email"]', email)
    page.fill('input[name="password"]', "Demo123!")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")


def capture(page, name: str, route: str, viewport: str):
    page.goto(f"{BASE_URL}{route}", wait_until="networkidle")
    html = page.content()
    dom_dir = OUT / "dom"
    shot_dir = OUT / "screenshots" / viewport
    dom_dir.mkdir(parents=True, exist_ok=True)
    shot_dir.mkdir(parents=True, exist_ok=True)
    if viewport == "desktop":
        (dom_dir / f"{name}.raw.html").write_text(html, encoding="utf-8")
        (dom_dir / f"{name}.html").write_text(normalize(html), encoding="utf-8")
    page.screenshot(path=str(shot_dir / f"{name}.png"), full_page=True)


def first_href(page, selector: str) -> str:
    value = page.locator(selector).first.get_attribute("href")
    if not value:
        raise RuntimeError(f"Missing route for selector: {selector}")
    return value


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    server = None
    if not os.getenv("REGRESSION_EXTERNAL_SERVER"):
        env = os.environ.copy()
        env.setdefault("DJANGO_DEBUG", "1")
        server = subprocess.Popen(
            [os.getenv("PYTHON", "python"), "manage.py", "runserver", "127.0.0.1:8011", "--noreload"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for _ in range(60):
            try:
                import urllib.request
                urllib.request.urlopen(f"{BASE_URL}/health", timeout=1)
                break
            except Exception:
                time.sleep(0.25)
        else:
            output = server.stdout.read() if server.stdout else ""
            raise RuntimeError(f"Django server failed to start: {output}")

    try:
        with sync_playwright() as p:
            launch_args = {"headless": True, "args": ["--no-sandbox"]}
            if Path(CHROMIUM).exists():
                launch_args["executable_path"] = CHROMIUM
            browser = p.chromium.launch(**launch_args)
            contexts = {
                "desktop": browser.new_context(viewport={"width": 1440, "height": 1000}),
                "mobile": browser.new_context(viewport={"width": 390, "height": 844}),
            }
            for viewport, context in contexts.items():
                page = context.new_page()
                capture(page, "login", "/login", viewport)
                login(page, "sarina@example.com")
                capture(page, "student", "/student", viewport)
                take_route = first_href(page, 'a[href*="/take"]')
                capture(page, "take_assessment", take_route, viewport)
                page.context.clear_cookies()

                login(page, "afshari@example.com")
                capture(page, "counselor", "/counselor", viewport)
                folder_routes = page.locator('a[href^="/students/"]').evaluate_all("els => els.map(e => e.getAttribute('href'))")
                if not folder_routes:
                    raise RuntimeError("No student folders found")
                capture(page, "student_folder", folder_routes[0], viewport)
                completed_route = None
                for route in folder_routes:
                    page.goto(f"{BASE_URL}{route}", wait_until="networkidle")
                    links = page.locator('a[href^="/attempts/"]').evaluate_all("els => els.map(e => e.getAttribute('href'))")
                    if links:
                        completed_route = links[0]
                        break
                if not completed_route:
                    raise RuntimeError("No completed attempt found; seed with --with-completed")
                capture(page, "attempt_detail", completed_route, viewport)
                capture(page, "assessment_library", "/assessment-library", viewport)
                page.context.clear_cookies()

                login(page, "supervisor@example.com")
                capture(page, "supervisor", "/supervisor", viewport)
                capture(page, "error_403", "/forbidden-baseline", viewport)
                context.close()
            browser.close()
    finally:
        if server:
            server.terminate()
            server.wait(timeout=10)
    print(f"Captured Django regression evidence in {OUT}")


if __name__ == "__main__":
    main()
