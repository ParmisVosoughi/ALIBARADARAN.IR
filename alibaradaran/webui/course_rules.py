"""قواعد خالص (بدون وابستگی به Django) امتیازدهی، سطح‌بندی و اعتبارسنجی آزمون ویدیوها."""
from __future__ import annotations

COMPLETION_BONUS = 50
LEVELS = [
    (0, "تازه‌کار"), (100, "کنجکاو"), (250, "کوشا"), (450, "پیشرو"), (700, "حرفه‌ای"),
    (1000, "ستاره"), (1400, "استاد"), (1900, "نابغه"), (2500, "اسطوره"), (3200, "افسانه"),
]
MAX_QUESTIONS = 30


def stars_for(score: int) -> int:
    return 3 if score >= 90 else 2 if score >= 75 else 1


def base_points(video_points: int, best_score: int) -> int:
    return round(video_points * best_score / 100)


def bonus_points(video_points: int, attempts: int, hours_since_unlock: float) -> int:
    """جایزهٔ بار اول قبولی: «بار اول» ۱۰٪ و «سرعت» (۲۴ ساعت ۱۵٪، ۷۲ ساعت ۸٪)."""
    bonus = 0
    if attempts <= 1:
        bonus += round(video_points * 0.10)
    if hours_since_unlock <= 24:
        bonus += round(video_points * 0.15)
    elif hours_since_unlock <= 72:
        bonus += round(video_points * 0.08)
    return bonus


def level_for(total: int) -> dict:
    idx = 0
    for i, (need, _name) in enumerate(LEVELS):
        if total >= need:
            idx = i
    cur = LEVELS[idx][0]
    nxt = LEVELS[idx + 1][0] if idx + 1 < len(LEVELS) else None
    pct = 100 if nxt is None else int((total - cur) * 100 / (nxt - cur))
    return {"number": idx + 1, "name": LEVELS[idx][1], "next_at": nxt, "pct": pct,
            "to_next": None if nxt is None else nxt - total}


def clean_questions(raw) -> tuple[list[dict], str]:
    """خروجی: (سوال‌های پاک‌شده، پیام خطا). هر سوال: text، options (۲ تا ۶)، correct (اندیس)، explanation."""
    if not isinstance(raw, list):
        return [], "ساختار سوال‌ها نامعتبر است."
    if len(raw) > MAX_QUESTIONS:
        return [], f"حداکثر {MAX_QUESTIONS} سوال مجاز است."
    out = []
    for n, q in enumerate(raw, 1):
        if not isinstance(q, dict):
            return [], f"سوال {n} نامعتبر است."
        text = str(q.get("text", "")).strip()[:500]
        opts = [str(o).strip()[:300] for o in (q.get("options") or []) if str(o).strip()]
        try:
            correct = int(q.get("correct"))
        except (TypeError, ValueError):
            correct = -1
        if not text:
            return [], f"متن سوال {n} خالی است."
        if not 2 <= len(opts) <= 6:
            return [], f"سوال {n} باید بین ۲ تا ۶ گزینه داشته باشد."
        if not 0 <= correct < len(opts):
            return [], f"برای سوال {n} گزینهٔ صحیح را مشخص کنید."
        out.append({"text": text, "options": opts, "correct": correct,
                    "explanation": str(q.get("explanation", "")).strip()[:500]})
    return out, ""


def grade(questions: list[dict], answers: dict) -> tuple[int, list[int]]:
    """answers: {اندیس سوال(str): اندیس گزینه}. خروجی: (درصد، اندیس سوال‌های غلط)."""
    if not questions:
        return 0, []
    wrong = []
    for i, q in enumerate(questions):
        try:
            ok = int(answers.get(str(i))) == q["correct"]
        except (TypeError, ValueError):
            ok = False
        if not ok:
            wrong.append(i)
    return round((len(questions) - len(wrong)) * 100 / len(questions)), wrong
