"""Smart reasoning skill via Ollama: summarize clipboard, explain code, draft emails."""

from __future__ import annotations

import logging
import re
from typing import Any

import pyperclip

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.reasoning")


def handle(query: str, context: dict[str, Any]) -> str:
    """Summarize clipboard text, explain code, or draft an email using the LLM brain."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")
    lowered = query.lower()

    if brain is None:
        return get_response(responses, "brain.ollama_unavailable", lang, model="gemma3")

    try:
        clip_text = ""
        try:
            clip_text = (pyperclip.paste() or "").strip()
        except Exception:
            pass

        if any(w in lowered for w in ("summarize clipboard", "clipboard summary", "கிளிப்போர்டை சுருக்கு", "கிளிப்போர்டு சுருக்கம்")):
            if not clip_text:
                return get_response(responses, "clipboard.empty", lang)
            prompt = (
                f"Summarize this text in 2 short spoken Tamil sentences:\n\n{clip_text[:3000]}"
                if lang == "ta"
                else f"Summarize this text in 2 concise sentences:\n\n{clip_text[:3000]}"
            )
            reply, _ = brain.respond(prompt, lang=lang)
            return reply

        if any(w in lowered for w in ("explain code", "explain this code", "கோடை விளக்கு", "குறியீட்டை விளக்கு")):
            code = re.sub(r"(explain code|explain this code|கோடை விளக்கு|குறியீட்டை விளக்கு)", "", query, flags=re.IGNORECASE).strip()
            target_code = code or clip_text
            if not target_code:
                return get_response(responses, "reasoning.missing_code", lang)
            prompt = (
                f"Explain what this code does in 2-3 short spoken Tamil sentences:\n\n{target_code[:3000]}"
                if lang == "ta"
                else f"Explain what this code does in 2-3 concise sentences:\n\n{target_code[:3000]}"
            )
            reply, _ = brain.respond(prompt, lang=lang)
            return reply

        # Draft email
        topic = re.sub(r"(draft email|write an email|write email|மின்னஞ்சல் வரை|ஈமெயில் எழுது)", "", query, flags=re.IGNORECASE).strip()
        if not topic:
            return get_response(responses, "reasoning.missing_email_topic", lang)
        prompt = (
            f"Draft a polite, concise email about: {topic}. Keep it brief."
            if lang == "en"
            else f"'{topic}' குறித்து ஒரு சிறிய, மரியாதையான மின்னஞ்சல் வரைவை உருவாக்கவும்."
        )
        reply, _ = brain.respond(prompt, lang=lang)
        return reply
    except Exception as exc:
        logger.exception("Reasoning skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register smart reasoning plugin (clipboard summary, code explanation, email drafting)."""
    return SkillSpec(
        name="reasoning",
        description="Summarize clipboard text, explain code, or draft emails using Ollama.",
        keywords={
            "ta": ["கிளிப்போர்டை சுருக்கு", "கிளிப்போர்டு சுருக்கம்", "கோடை விளக்கு", "குறியீட்டை விளக்கு", "மின்னஞ்சல் வரை", "ஈமெயில் எழுது"],
            "tanglish": ["clipboard summarize pannu", "code explain pannu", "email draft pannu"],
            "en": ["summarize clipboard", "clipboard summary", "explain code", "explain this code", "draft email", "write an email"],
        },
        handler=handle,
        priority=3,
    )
