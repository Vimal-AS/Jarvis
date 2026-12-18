"""Date skill: tells today's date and weekday in natural Tamil or English."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from core.lang_utils import date_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.date")


def handle(query: str, context: dict[str, Any]) -> str:
    """Return today's date and weekday in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    try:
        now = datetime.now()
        date_ta, weekday_ta = date_to_tamil(now)
        date_en = now.strftime("%B %d, %Y")
        weekday_en = now.strftime("%A")
        return get_response(
            responses,
            "date.today",
            lang,
            date_ta=date_ta,
            weekday_ta=weekday_ta,
            date_en=date_en,
            weekday_en=weekday_en,
        )
    except Exception as exc:
        logger.exception("Date skill failed: %s", exc)
        return get_response(responses, "date.error", lang)


def register() -> SkillSpec:
    """Register the date skill plugin."""
    return SkillSpec(
        name="date",
        description="Tell today's date and day of the week.",
        keywords={
            "ta": ["இன்றைய தேதி", "தேதி என்ன", "என்ன தேதி", "என்ன கிழமை", "இன்று என்ன நாள்", "தேதி"],
            "tanglish": ["thethi enna", "innaiku enna naal", "inniku date", "enna kizhamai", "enna date"],
            "en": ["today's date", "what date", "what day is it", "current date", "date today", "date"],
        },
        handler=handle,
        priority=1,
    )
