"""View-model for the redesigned DISC / LOWRY_COLORS result page.

Purely presentational: it only RE-READS the dict returned by
``profile_tests.build_profile_result`` (scores, percentages, levels, texts that
already exist there) plus the attempt's own metadata, and derives chart
geometry and the summary blocks the dashboard shows. Nothing here touches
scoring or analysis. Returns None when ``profile`` is None.
"""
from __future__ import annotations

import math

_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
RADAR_R = 70      # outer radius of the comparison chart (viewBox 200x200)
DONUT_R = 15.915  # circumference ~= 100, so dash lengths are plain percentages


def _local_jalali(value) -> str:
    """Persian (Shamsi) date + time; falls back to ISO if conversion fails."""
    from django.utils import timezone

    if not value:
        return "ثبت‌نشده"
    try:
        from webui.templatetags.jalali_tags import gregorian_to_jalali

        local = timezone.localtime(value) if timezone.is_aware(value) else value
        jy, jm, jd = gregorian_to_jalali(local.year, local.month, local.day)
        return f"{jy:04d}/{jm:02d}/{jd:02d} {local:%H:%M}"
    except Exception:  # a date problem must never break the page
        return value.isoformat(timespec="minutes")


def fa(value) -> str:
    return str(value).translate(_FA)


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(round(c * 255)):02x}" for c in rgb)


def _band(pct: int) -> tuple[str, str]:
    if pct <= 33:
        return "low", "در محدوده پایین"
    if pct <= 66:
        return "mid", "در محدوده متوسط"
    return "high", "در محدوده بالا"


def _tag(tagline, index):
    parts = [p.strip() for p in str(tagline).split("،") if p.strip()]
    return parts[index % len(parts)] if parts else ""


def _donut(rows):
    total = sum(float(r["score"]) for r in rows)
    out, offset = [], 0.0
    for r in rows:
        share = (float(r["score"]) / total * 100) if total > 0 else 0.0
        out.append({
            "key": r["key"], "name": r["name"], "color": _hex(r["rgb"]), "css": r["css"],
            "share": int(round(share)), "share_fa": fa(int(round(share))),
            "dash": f"{share:.3f} {100 - share:.3f}", "offset": f"{-offset:.3f}",
        })
        offset += share
    return out


def _radar(rows):
    """Axes in the fixed scale order (not rank order) so the shape is comparable."""
    ordered = sorted(rows, key=lambda r: r["_idx"])
    n = len(ordered)
    cx = cy = 100
    pts, axes = [], []
    for i, r in enumerate(ordered):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        x = cx + RADAR_R * r["pct"] / 100 * math.cos(ang)
        y = cy + RADAR_R * r["pct"] / 100 * math.sin(ang)
        pts.append(f"{x:.1f},{y:.1f}")
        lx, ly = cx + (RADAR_R + 22) * math.cos(ang), cy + (RADAR_R + 22) * math.sin(ang)
        axes.append({
            "x2": f"{cx + RADAR_R * math.cos(ang):.1f}", "y2": f"{cy + RADAR_R * math.sin(ang):.1f}",
            "lx": f"{lx:.1f}", "ly": f"{ly + 3:.1f}", "dx": f"{x:.1f}", "dy": f"{y:.1f}",
            "label": r["letter"], "pct_fa": fa(r["pct"]), "color": _hex(r["rgb"]),
        })
    rings = []
    for k in (25, 50, 75, 100):
        rr = RADAR_R * k / 100
        rings.append(" ".join(
            f"{cx + rr * math.cos(-math.pi / 2 + 2 * math.pi * i / n):.1f},{cy + rr * math.sin(-math.pi / 2 + 2 * math.pi * i / n):.1f}"
            for i in range(n)))
    return {"points": " ".join(pts), "axes": axes, "rings": rings}


def build_profile_dashboard(profile, attempt=None, counselor_notes=None):
    if not profile:
        return None
    rows = profile["rows"]
    desc = {d["key"]: d for d in profile["descriptions"]}
    order = {d["key"]: i for i, d in enumerate(profile["descriptions"])}
    for r in rows:
        r["_idx"] = order[r["key"]]
        r["pct_fa"] = fa(r["pct"])
        r["score_fa"] = fa(r["score"])
        r["max_fa"] = fa(r["max"])
        r["color"] = _hex(r["rgb"])
    is_disc = profile["kind"] == "disc"

    top = [r for r in rows if r["is_top"]] or rows[:1]
    if profile["is_mixed"] and not top:
        top = rows[:2]
    lead = top[:2] if len(top) > 1 else rows[:2][:1] + (rows[1:2] if rows[1]["pct"] >= 50 else [])
    lowest = rows[-1]

    overall = int(round(sum(r["pct"] for r in rows) / len(rows)))
    band, band_label = _band(overall)

    def take(field, scales, per):
        seen, out = set(), []
        for s in scales:
            for text in desc[s["key"]][field][:per]:
                if text not in seen:
                    seen.add(text)
                    out.append({"text": text, "color": s["color"], "owner": s["name"]})
        return out

    strengths = take("strengths", lead, 3)
    attention = take("growth", lead, 2)
    if lowest["key"] not in {s["key"] for s in lead}:
        attention += take("growth", [lowest], 1)
    characteristics = [
        {"title": t, "sub": _tag(desc[s["key"]]["tagline"], j), "color": s["color"], "css": s["css"]}
        for s in lead for j, t in enumerate(desc[s["key"]]["traits"][:3])
    ][:6]
    recommendations = [{"title": s["name"], "text": desc[s["key"]]["study"], "color": s["color"]} for s in lead]
    if lowest["key"] not in {s["key"] for s in lead}:
        recommendations.append({"title": lowest["name"], "text": desc[lowest["key"]]["study"], "color": lowest["color"]})

    dominant = None if profile["is_mixed"] else rows[0]
    interpretation = f"{profile['detail']} {profile['intro']}"
    counselor_summary = (
        f"{profile['headline'].replace('  |  ', '؛ ')}. "
        + (f"بالاترین نمره در «{rows[0]['name']}» ({rows[0]['pct_fa']}٪) و پایین‌ترین نمره در «{lowest['name']}» ({lowest['pct_fa']}٪) است. ")
        + (f"میانگین چهار بُعد {fa(overall)} از ۱۰۰ است. " if is_disc else "")
        + "پیشنهاد می‌شود نتیجه همراه با گفت‌وگوی چهره‌به‌چهره و مشاهده‌های رفتاری بررسی شود."
    )

    student = {}
    if attempt is not None:
        try:
            student_obj = attempt.assignment.student
            name = student_obj.user.name or student_obj.user.email
            student = {
                "name": name, "initial": (name or "؟")[:1],
                "grade": getattr(student_obj, "grade_level", "") or "", "date_fa": "",
            }
            if attempt.submitted_at:
                try:
                    _jalali = _local_jalali
                    student["date_fa"] = fa(_jalali(attempt.submitted_at).split(" ")[0])
                except Exception:  # a date problem must not hide the student card
                    student["date_fa"] = ""
        except Exception:  # missing optional data must never break the page
            student = {}

    notes = [n for n in (counselor_notes or []) if n]
    disc_type = None
    if is_disc and profile.get("type"):
        t = profile["type"]
        in_type = set(t["letters"])
        by_key = {r["key"]: r for r in rows}
        iso = lambda ch: f"\u2066{ch}\u2069"   # keep the Latin letter from reordering the RTL sentence
        chips = [
            {"letter": k, "css": by_key[k]["css"], "name": by_key[k]["name"].split(" (")[0],
             "pct": by_key[k]["pct"], "pct_fa": by_key[k]["pct_fa"], "level_label": by_key[k]["level_label"],
             "on": k in in_type and not t["balanced"], "high": by_key[k]["level"] == "high"}
            for k in ("D", "I", "S", "C")
        ]
        highs = [c for c in sorted(chips, key=lambda c: -c["pct"]) if c["high"]]
        if highs:
            high_note = "نمره‌ی " + " و ".join(f"{iso(c['letter'])} ({c['pct_fa']}٪)" for c in highs) + " در شما بالاست."
        else:
            top = by_key[t["letters"][0]]
            high_note = f"هیچ بُعدی در محدوده‌ی بالا نیست؛ بالاترین نمره مربوط به {iso(top['letter'])} ({top['pct_fa']}٪) است."
        low = rows[-1]
        low_note = "" if t["balanced"] else f"کم‌رنگ‌ترین بُعد شما {iso(low['letter'])} ({low['pct_fa']}٪) است."
        disc_type = {**t, "chips": chips, "high_note": high_note, "low_note": low_note}
    return {
        "type": disc_type,
        "student": student,
        "is_disc": is_disc,
        "overall": overall, "overall_fa": fa(overall), "overall_band": band, "overall_label": band_label,
        "overall_dash": f"{overall} {100 - overall}",
        "rows": rows,
        "donut": _donut(sorted(rows, key=lambda r: r["_idx"])) if not is_disc else None,
        "radar": _radar(rows) if is_disc else None,
        "dominant": dominant,
        "strengths": strengths, "attention": attention,
        "characteristics": characteristics, "recommendations": recommendations,
        "interpretation": interpretation,
        "counselor_summary": counselor_summary,
        "counselor_notes": notes,
    }
