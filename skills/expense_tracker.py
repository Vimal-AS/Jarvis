"""Voice Expense & Budget Tracker skill backed by SQLite (data/jarvis.db)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from core.config import DATA_DIR
from core.lang_utils import float_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.expense_tracker")

_CATEGORIES: dict[str, tuple[str, ...]] = {
    "food": ("food", "tea", "coffee", "lunch", "dinner", "breakfast", "snack", "டீ", "காபி", "சாப்பாடு", "உணவு", "மதிய உணவு"),
    "transport": ("petrol", "fuel", "bus", "auto", "cab", "uber", "ola", "train", "பெட்ரோல்", "பஸ்", "ஆட்டோ", "பயணம்"),
    "shopping": ("shopping", "clothes", "amazon", "flipkart", "buy", "வாங்க", "ஷாப்பிங்"),
    "bills": ("bill", "rent", "electricity", "wifi", "recharge", "இணையம்", "மின்சாரம்", "வாடகை", "ரீசார்ஜ்"),
}


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            yield conn
    finally:
        conn.close()


def _resolve_db_path(cfg: dict[str, Any]) -> Path:
    rel = cfg.get("database", {}).get("path", "data/jarvis.db")
    p = Path(rel)
    return p if p.is_absolute() else (DATA_DIR.parent / p)


def _detect_category(text: str) -> str:
    low = text.lower()
    for cat, kws in _CATEGORIES.items():
        if any(k in low for k in kws):
            return cat
    return "general"


def _fmt_amount(val: float) -> str:
    r = round(val, 2)
    return str(int(r)) if r.is_integer() else str(r)


def handle(query: str, context: dict[str, Any]) -> str:
    """Record daily expenses via voice or summarize today's/monthly spending."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    db_path = _resolve_db_path(cfg)
    lowered = query.lower()

    try:
        # 1. Delete last expense
        if any(w in lowered for w in ("delete last expense", "undo expense", "கடைசி செலவை அழி")):
            with _db(db_path) as conn:
                row = conn.execute("SELECT id, amount, note FROM expenses ORDER BY id DESC LIMIT 1").fetchone()
                if not row:
                    return get_response(responses, "expense.empty", lang)
                conn.execute("DELETE FROM expenses WHERE id = ?", (int(row["id"]),))
            amt_s = _fmt_amount(float(row["amount"]))
            return get_response(
                responses,
                "expense.deleted",
                lang,
                amount=float_to_tamil(amt_s) if lang == "ta" else amt_s,
            )

        # 2. Monthly or Today summary
        is_summary = any(
            w in lowered
            for w in (
                "monthly expense", "month expense", "total expense", "this month",
                "today expense", "today's expense", "how much spent",
                "இந்த மாத செலவு", "மொத்த செலவு", "இன்றைய செலவு", "செலவு எவ்வளவு",
                "month selavu", "selavu evlo",
            )
        )
        if is_summary:
            now = datetime.now()
            is_today = any(w in lowered for w in ("today", "இன்றைய", "இன்று", "innaiku"))
            prefix = now.strftime("%Y-%m-%d") if is_today else now.strftime("%Y-%m")
            with _db(db_path) as conn:
                rows = conn.execute(
                    "SELECT amount, category FROM expenses WHERE created_at LIKE ?",
                    (f"{prefix}%",),
                ).fetchall()
            if not rows:
                return get_response(responses, "expense.empty", lang)
            total = sum(float(r["amount"]) for r in rows)
            total_s = _fmt_amount(total)
            period_ta = "இன்று" if is_today else "இந்த மாதம்"
            period_en = "today" if is_today else "this month"
            return get_response(
                responses,
                "expense.summary",
                lang,
                period=period_ta if lang == "ta" else period_en,
                amount=float_to_tamil(total_s) if lang == "ta" else total_s,
                count=str(len(rows)),
            )

        # 3. Record expense
        amt_match = re.search(r"(\d+(?:\.\d{1,2})?)", lowered)
        if not amt_match:
            return get_response(responses, "expense.missing_amount", lang)

        amount = float(amt_match.group(1))
        category = _detect_category(query)
        note = query.strip()
        now_iso = datetime.now().isoformat(timespec="seconds")
        with _db(db_path) as conn:
            conn.execute(
                "INSERT INTO expenses (amount, category, note, created_at) VALUES (?, ?, ?, ?)",
                (amount, category, note, now_iso),
            )
        amt_s = _fmt_amount(amount)
        return get_response(
            responses,
            "expense.saved",
            lang,
            amount=float_to_tamil(amt_s) if lang == "ta" else amt_s,
            category=category,
        )
    except Exception as exc:
        logger.exception("Expense tracker failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register Expense & Budget Tracker plugin."""
    return SkillSpec(
        name="expense_tracker",
        description="Log personal expenses in SQLite and report today's or monthly spending totals.",
        keywords={
            "ta": ["செலவு", "ரூபாய் செலவு", "இந்த மாத செலவு", "இன்றைய செலவு", "செலவு எவ்வளவு", "கடைசி செலவை அழி"],
            "tanglish": ["selavu", "selavu evlo", "month selavu", "rupees spent"],
            "en": [
                "spent", "log expense", "add expense", "monthly expenses",
                "month expense", "today's expenses", "total expense", "delete last expense",
            ],
        },
        handler=handle,
        priority=3,
    )
