"""Reference table of the six Holland personality types (interests, traits,
suitable jobs), shown to the student under their result -- ONLY for the test
whose code is HOLLAND_TEST.

Texts are taken from the supplied table image, in the same order.
"""
from __future__ import annotations

import re

HOLLAND_TEST_CODE = "HOLLAND_TEST"


def is_holland_test_code(code) -> bool:
    return str(code or "").strip().upper() == HOLLAND_TEST_CODE


# `keywords` are only used to recognise which Holland type a result subscale
# belongs to (so the student's dominant type can be highlighted). They are
# matched against the normalised subscale name (ZWNJ -> space, Arabic ya/kaf
# -> Persian, lower-case).
HOLLAND_TYPES = (
    {
        "key": "R", "css": "r",
        "name": "اهل کار / واقع‌گرا",
        "interests": "علاقه‌مند به کار با وسایل و ماشین‌ها و بی‌علاقه به فعالیت‌های آموزشی و درمانی",
        "traits": ["اهل عمل", "خودمحور", "صرفه‌جو", "سرسخت", "مصر", "غیراجتماعی"],
        "jobs": "مشاغل فنی، کشاورزی و بعضی از مشاغل خدماتی",
        "keywords": ("واقع", "اهل کار", "realistic"),
    },
    {
        "key": "I", "css": "i",
        "name": "مسئله‌حل‌کن / جستجوگر",
        "interests": "علاقه‌مند به پژوهش و کارهای علمی در زمینه‌های ریاضی، فیزیک، شیمی",
        "traits": ["کنجکاو", "دقیق", "تحلیل‌گر", "پیچیده", "کنارگیر", "منتقد", "خوددار"],
        "jobs": "مشاغل علمی و پژوهشی، پزشکی و برخی از مشاغل مهندسی",
        "keywords": ("جستجو", "پژوهش", "تحقیق", "مسئله", "مساله", "مسأله", "investigative"),
    },
    {
        "key": "E", "css": "e",
        "name": "ترغیب‌کننده / متهور",
        "interests": "علاقه‌مند به فعالیت‌های رهبری، مدیریت، سیاسی و کسب درآمد اقتصادی و بی‌علاقه به امور پژوهشی",
        "traits": ["ماجراجو", "پرانرژی", "مطمئن به خود", "هیجان‌طلب", "سلطه‌جو"],
        "jobs": "مشاغل مدیریت، تجارت و فروشندگی",
        "keywords": ("ترغیب", "متهور", "کارآفرین", "کار آفرین", "بنگاه", "enterprising"),
    },
    {
        "key": "S", "css": "s",
        "name": "امدادگر / اجتماعی",
        "interests": "علاقه‌مند به امور آموزشی و درمانی و بی‌علاقه به امور فنی و ماشینی",
        "traits": ["اهل همکاری", "معاشرتی", "صبور", "مسئول", "صمیمی", "امدادگر"],
        "jobs": "مشاغل مربوط به تعلیم و تربیت، رفاه اجتماعی و موضوعات اخلاقی",
        "keywords": ("اجتماعی", "امدادگر", "social"),
    },
    {
        "key": "A", "css": "a",
        "name": "خلاق / هنری",
        "interests": "علاقه‌مند به فعالیت‌های پیچیده، ابتکاری و هنری و بی‌علاقه به کارهای قراردادی",
        "traits": ["عاطفی", "ابرازگر", "خیال‌پرداز", "شهودی", "آرمان‌گرا", "مستقل"],
        "jobs": "مشاغل هنر، موسیقی، ادبیات، بازیگری، مترجمی",
        "keywords": ("هنری", "خلاق", "artistic"),
    },
    {
        "key": "C", "css": "c",
        "name": "سازمان‌دهنده / متعارف",
        "interests": "علاقه‌مند به امور دفتری، تنظیم اطلاعات نوشتاری و پردازش داده‌ها",
        "traits": ["محتاط", "مطیع", "منظم", "صرفه‌جو", "دوراندیش", "وظیفه‌شناس"],
        "jobs": "مشاغل اداری و منشی‌گری، حسابداری، بایگانی",
        "keywords": ("متعارف", "قراردادی", "سازمان", "سنتی", "conventional"),
    },
)

_LETTERS = {t["key"] for t in HOLLAND_TYPES}


def _normalise(name) -> str:
    text = str(name or "").replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک").lower()
    return " ".join(text.split())


def match_holland_type(subscale_name) -> str | None:
    """Return the type key (R/I/E/S/A/C) a subscale name refers to, or None
    when it is unrecognised or ambiguous. Never guesses."""
    name = _normalise(subscale_name)
    hits = {t["key"] for t in HOLLAND_TYPES if any(word in name for word in t["keywords"])}
    for token in re.findall(r"[a-z]+", name):  # a bare letter such as "R" or "(R)"
        if len(token) == 1 and token.upper() in _LETTERS:
            hits.add(token.upper())
    return next(iter(hits)) if len(hits) == 1 else None


def dominant_type_keys(subscale_rows) -> set[str]:
    """Keys of the type(s) with the highest score. Returns an empty set (=no
    highlight) unless EVERY subscale maps to a distinct Holland type, so a
    wrong type is never highlighted."""
    scores: dict[str, int] = {}
    for row in subscale_rows:
        key = match_holland_type(row["name"])
        if key is None or key in scores:
            return set()
        scores[key] = row["score"]
    if len(scores) < 2:
        return set()
    best = max(scores.values())
    top = {key for key, score in scores.items() if score == best}
    return top if len(top) <= 3 else set()


def holland_table_rows(subscale_rows) -> list[dict]:
    top = dominant_type_keys(subscale_rows)
    return [{**t, "is_top": t["key"] in top} for t in HOLLAND_TYPES]


def holland_ranked_rows(subscale_rows) -> list[dict]:
    """Same rows as `holland_table_rows`, but ordered by the student's score
    (highest first) -- used by the counselor PDF. Each row gets a `score`
    (None when the type could not be matched to a subscale).

    Ties keep the default R-I-E-S-A-C order, and types whose subscale is
    missing/ambiguous go to the end in that same default order, so nothing is
    ever dropped or mis-ranked."""
    scores: dict[str, float] = {}
    for row in subscale_rows:
        key = match_holland_type(row["name"])
        if key is not None and key not in scores and row["score"] is not None:
            scores[key] = row["score"]
    rows = [{**t, "score": scores.get(t["key"])} for t in holland_table_rows(subscale_rows)]
    # sorted() is stable: equal scores / unscored rows keep the default order
    return sorted(rows, key=lambda r: (r["score"] is None, -(r["score"] or 0)))
