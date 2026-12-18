"""Daily briefing skill ('காலை வணக்கம்' / 'good morning'): time, weather, news, tasks."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path
from typing import Any

from core.config import DATA_DIR
from core.lang_utils import date_to_tamil, get_response, time_to_tamil
from skills import SkillSpec
from skills.news import fetch_headlines
from skills.notes_todos import get_pending_todos
from skills.weather import handle as weather_handle

logger = logging.getLogger("jarvis.skills.daily_briefing")


def handle(query: str, context: dict[str, Any]) -> str:
    """Deliver a morning/daily briefing combining time, date, weather, news, and tasks."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})

    try:
        now = datetime.now()
        parts: list[str] = []

        if lang == "ta":
            date_ta, weekday_ta = date_to_tamil(now)
            time_ta = time_to_tamil(now)
            parts.append(f"இனிய காலை வணக்கம் சார். இன்று {date_ta}, {weekday_ta} கிழமை, நேரம் {time_ta}.")
        else:
            parts.append(
                f"Good morning Sir. Today is {now.strftime('%A, %B %d')}, "
                f"and the time is {now.strftime('%I:%M %p').lstrip('0')}."
            )

        # Weather
        try:
            wx = weather_handle("weather", context)
            parts.append(wx)
        except Exception:
            pass

        # Headlines
        headlines = fetch_headlines(lang=lang, count=2)
        if headlines:
            prefix = "முக்கிய செய்திகள்:" if lang == "ta" else "Top headlines:"
            parts.append(f"{prefix} {'. '.join(headlines)}.")

        # Pending tasks
        db_rel = cfg.get("database", {}).get("path", "data/jarvis.db")
        db_path = Path(db_rel)
        if not db_path.is_absolute():
            db_path = DATA_DIR.parent / db_path
        tasks = get_pending_todos(db_path, limit=3)
        if tasks:
            prefix = "உங்கள் நிலுவை வேலைகள்:" if lang == "ta" else "Your pending tasks:"
            parts.append(f"{prefix} {'; '.join(tasks)}.")

        return " ".join(parts)
    except Exception as exc:
        logger.exception("Daily briefing failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the daily briefing skill plugin."""
    return SkillSpec(
        name="daily_briefing",
        description="Provide a daily briefing with time, date, weather, news, and pending tasks.",
        keywords={
            "ta": ["காலை வணக்கம்", "இன்றைய சுருக்கம்", "தினசரி தகவல்", "இன்றைய நிலவரம்"],
            "tanglish": ["kaalai vanakkam", "morning briefing", "daily briefing"],
            "en": ["good morning", "daily briefing", "morning briefing", "my day"],
        },
        handler=handle,
        priority=3,
    )
