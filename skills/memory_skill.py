"""Persistent SQLite memory skill: remember/recall facts and user profile."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.lang_utils import get_response, normalize_tanglish
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.memory")

_REMEMBER_PREFIXES = (
    "remember that", "remember", "keep in mind that", "keep in mind",
    "நினைவில் வைத்துக்கொள்", "நினைவு வைத்துக்கொள்", "நினைவில் கொள்",
    "ஞாபகம் வைத்துக்கொள்", "மறக்காதே",
)
_REMEMBER_SUFFIXES = (
    "என்று நினைவில் வைத்துக்கொள்", "என்று ஞாபகம் வைத்துக்கொள்",
    "nu nyabagam vechiko", "nu ninaivu vai", "nyabagam vechiko",
    "nyabagam vechukko", "ninaivu vai",
)
_FORGET_TRIGGERS = (
    "forget about", "forget that", "forget", "delete memory",
    "மறந்துவிடு", "நினைவை அழி", "நினைவிலிருந்து நீக்கு", "marandhudu",
)


def _strip_remember_framing(text: str) -> str:
    cleaned = text.strip()
    for prefix in sorted(_REMEMBER_PREFIXES, key=len, reverse=True):
        cleaned = re.sub(rf"^\s*{re.escape(prefix)}\s*[:,-]?\s*", "", cleaned, flags=re.IGNORECASE)
    for suffix in sorted(_REMEMBER_SUFFIXES, key=len, reverse=True):
        cleaned = re.sub(rf"\s*{re.escape(suffix)}\s*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip(" .,:-")


def handle(query: str, context: dict[str, Any]) -> str:
    """Handle remembering, recalling, and forgetting facts or user's name."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    memory = context.get("memory")
    if memory is None:
        return get_response(responses, "memory.error", lang)

    try:
        raw = query.strip()
        lowered = raw.lower()
        norm = normalize_tanglish(lowered)

        # 1. Ask user's name
        if any(
            phrase in lowered or phrase in norm
            for phrase in (
                "what is my name", "what's my name", "who am i",
                "என் பெயர் என்ன", "என்னோட பெயர் என்ன", "en peru enna",
            )
        ):
            name = memory.get_preference("user_name")
            if name:
                return get_response(responses, "memory.name_recalled", lang, name=name)
            return get_response(responses, "memory.name_unknown", lang)

        # 2. Set user's name
        name_match = re.search(
            r"(?:my name is|call me|i am|என் பெயர்|எனது பெயர்|en peru|naan)\s+([A-Za-z\u0B80-\u0BFF]+(?:\s+[A-Za-z\u0B80-\u0BFF]+)?)",
            raw,
            flags=re.IGNORECASE,
        )
        if name_match and "என்ன" not in lowered and "what" not in lowered and "enna" not in lowered:
            name = name_match.group(1).strip(" .,!?")
            memory.set_preference("user_name", name)
            return get_response(responses, "memory.name_saved", lang, name=name)

        # 3. Forget a fact
        if any(t in lowered or t in norm for t in _FORGET_TRIGGERS):
            target = raw
            for t in sorted(_FORGET_TRIGGERS, key=len, reverse=True):
                target = re.sub(re.escape(t), " ", target, flags=re.IGNORECASE)
            deleted = memory.forget_facts(target.strip())
            if deleted > 0:
                return get_response(responses, "memory.forgotten", lang)
            return get_response(responses, "memory.not_found", lang)

        # 4. Save a fact
        is_save = any(p in lowered for p in _REMEMBER_PREFIXES) or any(
            s in lowered or s in norm for s in _REMEMBER_SUFFIXES
        )
        if is_save and not any(
            q in lowered or q in norm
            for q in ("what do you remember", "என்ன நினைவில்", "என்னென்ன நினைவில்", "nyabagam irukka")
        ):
            fact = _strip_remember_framing(raw)
            if not fact:
                return get_response(responses, "memory.empty_fact", lang)
            memory.save_fact(fact)
            return get_response(responses, "memory.saved", lang, fact=fact)

        # 5. List all remembered facts
        if any(
            p in lowered or p in norm
            for p in (
                "what do you remember", "list memories", "my memories",
                "என்னென்ன நினைவில்", "என்ன நினைவில்", "nyabagam irukka", "ninaivu irukka",
            )
        ):
            facts = memory.list_facts(limit=10)
            if not facts:
                return get_response(responses, "memory.not_found", lang)
            return get_response(responses, "memory.recalled", lang, facts="; ".join(facts))

        # 6. Recall specific fact ("where is my bike key" / "bike key enga irukku")
        matches = memory.search_facts(raw, limit=3)
        if not matches:
            return get_response(responses, "memory.not_found", lang)
        return get_response(responses, "memory.recalled", lang, facts="; ".join(matches))
    except Exception as exc:
        logger.exception("Memory skill failed: %s", exc)
        return get_response(responses, "memory.error", lang)


def register() -> SkillSpec:
    """Register the persistent memory skill plugin."""
    return SkillSpec(
        name="memory",
        description="Remember, recall, or forget personal facts and user's name.",
        keywords={
            "ta": [
                "நினைவில் வைத்துக்கொள்", "நினைவு வைத்துக்கொள்", "நினைவில் கொள்",
                "ஞாபகம் வைத்துக்கொள்", "என் பெயர்", "எனது பெயர்",
                "என்னென்ன நினைவில்", "என்ன நினைவில்", "மறந்துவிடு",
                "நினைவை அழி", "எங்கே இருக்கிறது", "எங்கே உள்ளது",
            ],
            "tanglish": [
                "nyabagam vechiko", "nyabagam vechukko", "nyabagam irukka",
                "ninaivu vai", "ninaivu irukka", "en peru", "enga irukku",
                "marandhudu",
            ],
            "en": [
                "remember that", "remember", "what do you remember",
                "where is my", "my name is", "what is my name",
                "forget about", "forget",
            ],
        },
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Fact to remember, recall, or forget."},
            },
        },
        handler=handle,
        priority=2,
    )
