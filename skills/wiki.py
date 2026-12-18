"""Wikipedia lookup skill supporting Tamil (ta) and English (en) Wikipedia."""

from __future__ import annotations

import logging
import re
from typing import Any
import urllib.parse

import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.wiki")

_STRIP_WIKI = (
    "விக்கிபீடியாவில்", "விக்கிபீடியா", "பற்றி சொல்", "என்றால் என்ன", "யார்",
    "wikipedia", "wiki", "who is", "what is", "tell me about", "explain",
    "pathhi sollu", "pathi sollu", "na enna", "yaaru",
)


def _extract_topic(query: str) -> str:
    cleaned = query.strip()
    for word in sorted(_STRIP_WIKI, key=len, reverse=True):
        cleaned = re.sub(re.escape(word), " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[?.,!]", " ", cleaned)
    return " ".join(cleaned.split())


def _query_wikipedia(topic: str, wiki_lang: str) -> str:
    headers = {"User-Agent": "JARVIS-Assistant/1.0"}
    search_url = f"https://{wiki_lang}.wikipedia.org/w/api.php"
    search_resp = requests.get(
        search_url,
        params={
            "action": "query",
            "list": "search",
            "srsearch": topic,
            "srlimit": 1,
            "format": "json",
        },
        headers=headers,
        timeout=6,
    )
    search_resp.raise_for_status()
    hits = search_resp.json().get("query", {}).get("search", [])
    if not hits:
        return ""

    title = hits[0]["title"]
    encoded_title = urllib.parse.quote(title.replace(" ", "_"), safe="")
    summary_url = f"https://{wiki_lang}.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
    sum_resp = requests.get(summary_url, headers=headers, timeout=6)
    sum_resp.raise_for_status()
    extract = str(sum_resp.json().get("extract", "")).strip()
    if not extract:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", extract) if s.strip()]
    return " ".join(sentences[:2])


def handle(query: str, context: dict[str, Any]) -> str:
    """Fetch a concise Wikipedia summary in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    topic = _extract_topic(query)
    if not topic:
        return get_response(responses, "wiki.missing_topic", lang)

    try:
        summary = _query_wikipedia(topic, "ta" if lang == "ta" else "en")
        if not summary and lang == "ta":
            # Fallback to English Wikipedia if Tamil page is missing, and translate if possible
            en_summary = _query_wikipedia(topic, "en")
            if en_summary:
                try:
                    from deep_translator import GoogleTranslator

                    summary = GoogleTranslator(source="en", target="ta").translate(en_summary)
                except Exception:
                    summary = en_summary

        if not summary:
            return get_response(responses, "wiki.not_found", lang, topic=topic)
        return get_response(responses, "wiki.result", lang, topic=topic, summary=summary)
    except requests.ConnectionError:
        return get_response(responses, "wiki.offline", lang)
    except Exception as exc:
        logger.exception("Wikipedia skill failed: %s", exc)
        return get_response(responses, "wiki.error", lang)


def register() -> SkillSpec:
    """Register the Wikipedia skill plugin."""
    return SkillSpec(
        name="wikipedia",
        description="Look up a topic on Tamil or English Wikipedia.",
        keywords={
            "ta": ["விக்கிபீடியா", "என்றால் என்ன", "யார்", "பற்றி சொல்"],
            "tanglish": ["wikipedia", "na enna", "pathi sollu", "yaaru"],
            "en": ["wikipedia", "wiki", "who is", "tell me about"],
        },
        parameters={
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic or person to look up."},
            },
        },
        handler=handle,
        priority=1,
    )
