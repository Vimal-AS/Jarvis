"""Live cricket scores skill using free public RSS feeds (no API key)."""

from __future__ import annotations

import logging
from typing import Any

import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.cricket")

CRICKET_FEEDS = (
    "https://static.cricinfo.com/rss/livescores.xml",
    "https://www.cricbuzz.com/rss-feed",
)


def handle(query: str, context: dict[str, Any]) -> str:
    """Fetch live cricket match scores from free RSS feeds."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})

    try:
        scores: list[str] = []
        for url in CRICKET_FEEDS:
            try:
                resp = requests.get(url, timeout=6, headers={"User-Agent": "JARVIS/1.0"})
                resp.raise_for_status()
                import feedparser

                parsed = feedparser.parse(resp.content)
                for entry in parsed.entries[:4]:
                    title = str(entry.get("title", "")).strip()
                    if title:
                        scores.append(title)
                if scores:
                    break
            except Exception as exc:
                logger.debug("Cricket RSS %s failed: %s", url, exc)

        if not scores:
            return get_response(responses, "cricket.no_matches", lang)

        return get_response(responses, "cricket.scores", lang, scores="; ".join(scores[:3]))
    except requests.ConnectionError:
        return get_response(responses, "cricket.offline", lang)
    except Exception as exc:
        logger.exception("Cricket skill failed: %s", exc)
        return get_response(responses, "cricket.error", lang)


def register() -> SkillSpec:
    """Register the live cricket scores plugin."""
    return SkillSpec(
        name="cricket",
        description="Check live cricket scores from free RSS feeds.",
        keywords={
            "ta": ["கிரிக்கெட் ஸ்கோர்", "கிரிக்கெட்", "மேட்ச் ஸ்கோர்", "ஸ்கோர் என்ன"],
            "tanglish": ["cricket score", "match score", "score enna"],
            "en": ["cricket score", "cricket scores", "live cricket", "match score", "cricket"],
        },
        handler=handle,
        priority=2,
    )
