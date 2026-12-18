"""Dictionary skill using the Free Dictionary API (no key) + Tamil meaning support."""

from __future__ import annotations

import logging
import re
from typing import Any

import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.dictionary")

_STRIP_DICT = (
    "அகராதி", "அர்த்தம் என்ன", "அர்த்தம்", "பொருள் என்ன", "பொருள்",
    "define", "definition of", "meaning of", "dictionary", "what does", "mean",
    "artham enna", "meaning enna", "artham",
)


def _extract_word(query: str) -> str:
    cleaned = query.strip()
    for phrase in sorted(_STRIP_DICT, key=len, reverse=True):
        cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[?.,!\"']", " ", cleaned)
    tokens = cleaned.split()
    return tokens[-1] if tokens else ""


def handle(query: str, context: dict[str, Any]) -> str:
    """Look up a word definition and optional Tamil meaning."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    word = _extract_word(query)
    if not word:
        return get_response(responses, "dictionary.missing_word", lang)

    try:
        from deep_translator import GoogleTranslator

        # If Tamil word was queried, translate to English to look up definition
        lookup_word = word
        if re.search(r"[\u0B80-\u0BFF]", word):
            lookup_word = GoogleTranslator(source="ta", target="en").translate(word).split()[0]

        resp = requests.get(
            f"https://api.dictionaryapi.dev/api/v2/entries/en/{lookup_word.lower()}",
            timeout=6,
        )
        if resp.status_code == 404:
            return get_response(responses, "dictionary.not_found", lang, word=word)
        resp.raise_for_status()
        entries = resp.json()
        meanings = entries[0].get("meanings", [])
        definition = meanings[0]["definitions"][0]["definition"]

        if lang == "ta":
            try:
                ta_word = GoogleTranslator(source="en", target="ta").translate(lookup_word)
                ta_def = GoogleTranslator(source="en", target="ta").translate(definition)
                return get_response(
                    responses,
                    "dictionary.meaning",
                    "ta",
                    word=word,
                    meaning=f"{ta_word} — {ta_def}",
                )
            except Exception:
                return get_response(responses, "dictionary.meaning", "ta", word=word, meaning=definition)

        return get_response(responses, "dictionary.meaning", "en", word=lookup_word, meaning=definition)
    except requests.ConnectionError:
        return get_response(responses, "dictionary.offline", lang)
    except Exception as exc:
        logger.exception("Dictionary skill failed: %s", exc)
        return get_response(responses, "dictionary.error", lang)


def register() -> SkillSpec:
    """Register the dictionary skill plugin."""
    return SkillSpec(
        name="dictionary",
        description="Look up word meanings and definitions.",
        keywords={
            "ta": ["அகராதி", "அர்த்தம் என்ன", "பொருள் என்ன", "அர்த்தம்"],
            "tanglish": ["artham enna", "meaning enna", "dictionary"],
            "en": ["define", "definition of", "meaning of", "dictionary"],
        },
        handler=handle,
        priority=2,
    )
