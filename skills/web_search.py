"""Web search skill using free DuckDuckGo search."""

from __future__ import annotations

import logging
import re
from typing import Any

from duckduckgo_search import DDGS

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.web_search")

_STRIP_SEARCH_WORDS = (
    "இணையத்தில் தேடு", "கூகுளில் தேடு", "தேடு", "பற்றி சொல்", "என்றால் என்ன",
    "search for", "search about", "google", "duckduckgo", "look up", "search",
    "search pannu", "thedu", "pathhi sollu", "pathi sollu", "na enna", "jarvis",
)


def _extract_search_query(text: str) -> str:
    cleaned = text.strip()
    for word in sorted(_STRIP_SEARCH_WORDS, key=len, reverse=True):
        cleaned = re.sub(re.escape(word), " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[?.,!]", " ", cleaned)
    return " ".join(cleaned.split())


def handle(query: str, context: dict[str, Any]) -> str:
    """Search DuckDuckGo and return a concise spoken summary."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    search_query = _extract_search_query(query)
    if not search_query:
        return get_response(responses, "web_search.missing_query", lang)

    try:
        region = "in-en" if lang == "en" else "wt-wt"
        with DDGS() as ddgs:
            results = list(ddgs.text(search_query, region=region, max_results=3))

        if not results:
            return get_response(responses, "web_search.no_results", lang, query=search_query)

        top = results[0]
        title = (top.get("title") or "").strip()
        snippet = (top.get("body") or "").strip()
        summary = f"{title}. {snippet}" if title and snippet else (snippet or title)
        # Keep spoken summary concise (under ~240 chars)
        if len(summary) > 240:
            summary = summary[:237].rsplit(" ", 1)[0] + "..."

        return get_response(
            responses,
            "web_search.result",
            lang,
            query=search_query,
            summary=summary,
        )
    except Exception as exc:
        msg = str(exc).lower()
        if "connect" in msg or "network" in msg or "timeout" in msg:
            return get_response(responses, "web_search.offline", lang)
        logger.exception("Web search failed: %s", exc)
        return get_response(responses, "web_search.error", lang)


def register() -> SkillSpec:
    """Register the web search skill plugin."""
    return SkillSpec(
        name="web_search",
        description="Search the web using DuckDuckGo.",
        keywords={
            "ta": ["இணையத்தில் தேடு", "கூகுளில் தேடு", "தேடு"],
            "tanglish": ["search pannu", "thedu", "google pannu"],
            "en": ["search for", "search about", "look up", "duckduckgo", "search"],
        },
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string."},
            },
            "required": ["query"],
        },
        handler=handle,
        priority=1,
    )
