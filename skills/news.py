"""News headlines skill using free RSS feeds (Tamil & English)."""

from __future__ import annotations

import logging
from typing import Any

import feedparser
import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.news")

TAMIL_FEEDS = (
    "https://feeds.bbci.co.uk/tamil/rss.xml",
    "https://tamil.oneindia.com/rss/feeds/tamil-news-fb.xml",
)
ENGLISH_FEEDS = (
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.bbci.co.uk/news/india/rss.xml",
)


def fetch_headlines(lang: str = "ta", count: int = 3) -> list[str]:
    """Fetch top news headlines from free RSS feeds."""
    feeds = TAMIL_FEEDS if lang == "ta" else ENGLISH_FEEDS
    for url in feeds:
        try:
            resp = requests.get(url, timeout=6, headers={"User-Agent": "JARVIS/1.0"})
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
            titles = [
                str(entry.get("title", "")).strip()
                for entry in parsed.entries[:count]
                if entry.get("title")
            ]
            if titles:
                return titles
        except Exception as exc:
            logger.debug("RSS feed %s failed: %s", url, exc)
    return []


def handle(query: str, context: dict[str, Any]) -> str:
    """Return top news headlines in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    try:
        titles = fetch_headlines(lang=lang, count=3)
        if not titles:
            return get_response(responses, "news.unavailable", lang)
        joined = ". ".join(titles)
        return get_response(responses, "news.headlines", lang, headlines=joined)
    except Exception as exc:
        logger.exception("News skill failed: %s", exc)
        return get_response(responses, "news.error", lang)


def register() -> SkillSpec:
    """Register the news headlines skill plugin."""
    return SkillSpec(
        name="news",
        description="Read latest Tamil or English news headlines from RSS feeds.",
        keywords={
            "ta": ["செய்திகள்", "தலைப்புச் செய்திகள்", "இன்றைய செய்தி", "நியூஸ்"],
            "tanglish": ["seithi", "seidhi", "news enna", "today news", "tamil news"],
            "en": ["news headlines", "latest news", "today's news", "headlines", "news"],
        },
        handler=handle,
        priority=2,
    )
