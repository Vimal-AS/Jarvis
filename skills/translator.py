"""Tamil <-> English translation skill using deep-translator (free)."""

from __future__ import annotations

import logging
import re
from typing import Any

from deep_translator import GoogleTranslator

from core.lang_utils import contains_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.translator")

_STRIP_TRANS = (
    "தமிழில் மொழிபெயர்", "ஆங்கிலத்தில் மொழிபெயர்", "மொழிபெயர்", "தமிழில் என்ன",
    "ஆங்கிலத்தில் என்ன", "translate to tamil", "translate to english",
    "in tamil", "in english", "translate", "tamil la sollu", "english la sollu",
)


def handle(query: str, context: dict[str, Any]) -> str:
    """Translate text between Tamil and English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("to english", "in english", "ஆங்கிலத்தில்", "english la")):
            target = "en"
        elif any(w in lowered for w in ("to tamil", "in tamil", "தமிழில்", "tamil la")):
            target = "ta"
        else:
            target = "en" if contains_tamil(query) else "ta"

        cleaned = query.strip()
        for phrase in sorted(_STRIP_TRANS, key=len, reverse=True):
            cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
        cleaned = " ".join(cleaned.split()).strip(" :,-'\"")
        if not cleaned:
            return get_response(responses, "translator.missing_text", lang)

        translated = GoogleTranslator(source="auto", target=target).translate(cleaned)
        return get_response(
            responses,
            "translator.result",
            lang,
            translated=translated,
            target_ta="தமிழ்" if target == "ta" else "ஆங்கிலம்",
            target_en="Tamil" if target == "ta" else "English",
        )
    except Exception as exc:
        msg = str(exc).lower()
        if "connect" in msg or "network" in msg or "timeout" in msg:
            return get_response(responses, "translator.offline", lang)
        logger.exception("Translation failed: %s", exc)
        return get_response(responses, "translator.error", lang)


def register() -> SkillSpec:
    """Register the Tamil<->English translator skill."""
    return SkillSpec(
        name="translator",
        description="Translate words or sentences between Tamil and English.",
        keywords={
            "ta": ["மொழிபெயர்", "தமிழில் மொழிபெயர்", "ஆங்கிலத்தில் மொழிபெயர்", "தமிழில் என்ன", "ஆங்கிலத்தில் என்ன"],
            "tanglish": ["translate pannu", "tamil la sollu", "english la sollu"],
            "en": ["translate to tamil", "translate to english", "translate", "in tamil", "in english"],
        },
        handler=handle,
        priority=3,
    )
