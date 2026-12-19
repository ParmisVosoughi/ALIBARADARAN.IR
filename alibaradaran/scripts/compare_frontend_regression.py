#!/usr/bin/env python3
"""Compare frozen baseline to post-migration DOM and screenshots.

The gate is byte-strict for CSS, strict for route/form/DOM signatures, and uses
small perceptual thumbnails for screenshots so dynamic dates/anti-aliasing do
not create false failures while layout changes still fail.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tests" / "frontend_regression" / "baseline"
CURRENT = ROOT / "tests" / "frontend_regression" / "current"
MAX_SCREENSHOT_RMS = float("0.12")


def _collapse_dynamic_collections(soup: BeautifulSoup) -> None:
    # Record counts are data, not frontend structure. Keep representative nodes
    # so the gate catches markup/class changes without requiring identical seeds.
    for grid in soup.select(".grid.cards-3"):
        cards = list(grid.select(":scope > article.card"))
        kept = []
        for card in cards:
            badge = card.select_one(".badge")
            category = " ".join(sorted(badge.get("class", []))) if badge else "card"
            if category not in kept:
                kept.append(category)
            else:
                card.decompose()
    for selector in ("tbody", ".student-links", ".questions", ".counselor-block"):
        for container in soup.select(selector):
            direct = [child for child in container.find_all(recursive=False) if getattr(child, "name", None)]
            for child in direct[1:]:
                child.decompose()


def signature(path: Path) -> list[tuple[str, str, str]]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    _collapse_dynamic_collections(soup)
    result = []
    for node in soup.find_all(True):
        classes = " ".join(sorted(node.get("class", [])))
        identity = str(node.get("id", ""))
        if node.name == "input":
            identity += f'|{node.get("name", "")}|{node.get("type", "")}'
        if node.name == "form":
            action = re.sub(r"\d+", "<id>", str(node.get("action", "")))
            identity += f'|{node.get("method", "").upper()}|{action}'
        result.append((node.name, classes, identity))
    return result


def screenshot_distance(expected: Path, actual: Path) -> float:
    with Image.open(expected).convert("L") as left, Image.open(actual).convert("L") as right:
        # Compare the initial viewport rather than variable-length record lists.
        width = min(left.width, right.width)
        height = min(left.height, right.height, 1000 if width > 500 else 844)
        left = left.crop((0, 0, width, height)).resize((96, 128))
        right = right.crop((0, 0, width, height)).resize((96, 128))
        diff = ImageChops.difference(left, right)
        return ImageStat.Stat(diff).rms[0] / 255.0


def main() -> int:
    problems: list[str] = []
    expected_css = (BASE / "css.sha256").read_text().split()[0]
    actual_css = hashlib.sha256((ROOT / "static" / "style.css").read_bytes()).hexdigest()
    if expected_css != actual_css:
        problems.append(f"CSS hash changed: {actual_css}")
    inventory = json.loads((BASE / "inventory.json").read_text(encoding="utf-8"))
    for page in inventory["pages"]:
        base_dom = BASE / "dom" / f"{page}.html"
        current_dom = CURRENT / "dom" / f"{page}.html"
        if not current_dom.exists():
            problems.append(f"Missing current DOM: {page}")
            continue
        if signature(base_dom) != signature(current_dom):
            problems.append(f"DOM structure changed: {page}")
        for viewport in inventory["viewports"]:
            expected_shot = BASE / "screenshots" / viewport / f"{page}.png"
            actual_shot = CURRENT / "screenshots" / viewport / f"{page}.png"
            if not actual_shot.exists() or actual_shot.stat().st_size < 1000:
                problems.append(f"Missing screenshot: {viewport}/{page}")
                continue
            distance = screenshot_distance(expected_shot, actual_shot)
            if distance > MAX_SCREENSHOT_RMS:
                problems.append(f"Screenshot changed: {viewport}/{page} rms={distance:.4f}")
    if problems:
        print("Frontend regression gate FAILED")
        print("\n".join(f"- {item}" for item in problems))
        return 1
    print("Frontend regression gate PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
