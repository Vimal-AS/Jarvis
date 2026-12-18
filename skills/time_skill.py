"""Time skill: tells the current local time in natural Tamil or English."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from core.lang_utils import get_response, time_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.time")


def handle(query: str, context: dict[str, Any]) -> str:
    """Return current time formatted in Tamil words or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    try:
        now = datetime.now()
        time_ta = time_to_tamil(now)
        time_en = now.strftime("%I:%M %p").lstrip("0")
        return get_response(
            responses,
            "time.now",
            lang,
            time_ta=time_ta,
            time_en=time_en,
        )
    except Exception as exc:
        logger.exception("Time skill failed: %s", exc)
        return get_response(responses, "time.error", lang)


def register() -> SkillSpec:
    """Register the time skill plugin."""
    return SkillSpec(
        name="time",
        description="Tell the current local time.",
        keywords={
            "ta": ["மணி என்ன", "நேரம் என்ன", "என்ன மணி", "இப்போது மணி", "நேரம்"],
            "tanglish": ["mani enna", "neram enna", "ippo mani", "enna mani", "enna time"],
            "en": ["what time", "current time", "tell me the time", "time now", "time"],
        },
        handler=handle,
        priority=1,
    )
