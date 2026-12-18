"""YouTube opener skill: opens YouTube or searches YouTube in the default browser."""

from __future__ import annotations

import logging
import re
from typing import Any
import urllib.parse
import webbrowser

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.youtube_open")

_STRIP_YT_WORDS = (
    "யூடியூப் திற", "யூடியூபில் தேடு", "யூடியூபில்", "யூடியூப்", "திற", "தேடு",
    "open youtube", "youtube open pannu", "youtube thira", "search youtube for",
    "search on youtube", "youtube search", "youtube la", "youtube", "open", "play",
)


def _extract_yt_query(text: str) -> str:
    cleaned = text.strip()
    for word in sorted(_STRIP_YT_WORDS, key=len, reverse=True):
        cleaned = re.sub(re.escape(word), " ", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split())
    return cleaned


def handle(query: str, context: dict[str, Any]) -> str:
    """Open YouTube home or search results in the user's browser."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    try:
        yt_query = _extract_yt_query(query)
        if yt_query:
            encoded = urllib.parse.quote_plus(yt_query)
            url = f"https://www.youtube.com/results?search_query={encoded}"
            webbrowser.open(url)
            return get_response(responses, "youtube_open.opening_search", lang, query=yt_query)

        webbrowser.open("https://www.youtube.com")
        return get_response(responses, "youtube_open.opening_home", lang)
    except Exception as exc:
        logger.exception("YouTube open skill failed: %s", exc)
        return get_response(responses, "youtube_open.error", lang)


def register() -> SkillSpec:
    """Register the YouTube open skill plugin."""
    return SkillSpec(
        name="youtube_open",
        description="Open YouTube or search for a topic on YouTube.",
        keywords={
            "ta": ["யூடியூப் திற", "யூடியூபில் தேடு", "யூடியூப்"],
            "tanglish": ["youtube thira", "youtube open pannu", "youtube la", "youtube podu"],
            "en": ["open youtube", "search youtube", "youtube"],
        },
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional YouTube search query."},
            },
        },
        handler=handle,
        priority=2,
    )
