"""Clipboard read/write skill using pyperclip."""

from __future__ import annotations

import logging
import re
from typing import Any

import pyperclip

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.clipboard")


def handle(query: str, context: dict[str, Any]) -> str:
    """Read from or write to the system clipboard."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("copy", "write to clipboard", "நகலெடு", "காப்பி செய்", "copy pannu")):
            text_to_copy = query.strip()
            for phrase in (
                "copy to clipboard", "write to clipboard", "copy this", "copy",
                "நகலெடு", "காப்பி செய்", "copy pannu",
            ):
                text_to_copy = re.sub(re.escape(phrase), " ", text_to_copy, flags=re.IGNORECASE)
            text_to_copy = " ".join(text_to_copy.split()).strip(" :,-")
            if not text_to_copy:
                return get_response(responses, "clipboard.missing_text", lang)
            pyperclip.copy(text_to_copy)
            return get_response(responses, "clipboard.copied", lang, text=text_to_copy)

        content = (pyperclip.paste() or "").strip()
        if not content:
            return get_response(responses, "clipboard.empty", lang)
        preview = content[:220] + ("..." if len(content) > 220 else "")
        return get_response(responses, "clipboard.read", lang, text=preview)
    except Exception as exc:
        logger.exception("Clipboard skill failed: %s", exc)
        return get_response(responses, "clipboard.error", lang)


def register() -> SkillSpec:
    """Register the clipboard read/write plugin."""
    return SkillSpec(
        name="clipboard",
        description="Read from or copy text to the system clipboard.",
        keywords={
            "ta": ["கிளிப்போர்டு படி", "கிளிப்போர்டு", "நகலெடு", "காப்பி செய்"],
            "tanglish": ["clipboard padi", "copy pannu"],
            "en": ["read clipboard", "what is on my clipboard", "clipboard", "copy to clipboard", "copy this"],
        },
        handler=handle,
        priority=2,
    )
