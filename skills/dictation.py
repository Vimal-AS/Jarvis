"""Dictation skill: type spoken Tamil or English text using pyautogui + Unicode clipboard paste."""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

import pyautogui
import pyperclip

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.dictation")


def _type_unicode_text(text: str) -> None:
    """Type Unicode text (including Tamil script) reliably via clipboard paste + fallback."""
    if text.isascii():
        pyautogui.write(text, interval=0.02)
        return
    prev = ""
    try:
        prev = pyperclip.paste()
    except Exception:
        pass
    pyperclip.copy(text)
    mod = "command" if sys.platform == "darwin" else "ctrl"
    pyautogui.hotkey(mod, "v")
    if prev:
        try:
            pyperclip.copy(prev)
        except Exception:
            pass


def handle(query: str, context: dict[str, Any]) -> str:
    """Type specified text directly or enter continuous voice dictation mode."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    listener = context.get("listener")
    speaker = context.get("speaker")
    lowered = query.lower()

    try:
        # 1. Interactive continuous dictation if requested and mic listener is attached
        if any(w in lowered for w in ("dictation mode", "start dictation", "டிக்டேஷன் மோட்", "டிக்டேஷன்")):
            if listener is None:
                return get_response(responses, "dictation.no_listener", lang)
            start_msg = get_response(responses, "dictation.started", lang)
            print(f"[JARVIS] {start_msg}")
            if speaker:
                speaker.speak(start_msg, lang=lang)

            typed_count = 0
            while True:
                spoken, _ = listener.listen_once(lang=lang)
                if not spoken:
                    continue
                if any(stop_w in spoken.lower() for stop_w in ("stop dictation", "நிறுத்து", "போதும்", "stop")):
                    break
                _type_unicode_text(spoken + " ")
                typed_count += 1
            return get_response(responses, "dictation.stopped", lang, count=str(typed_count))

        # 2. Single-shot dictation ("type hello world" / "எழுது வணக்கம்")
        text_to_type = query.strip()
        for phrase in ("type this", "type", "dictate", "எழுது", "டைப் செய்", "type pannu"):
            text_to_type = re.sub(rf"^\s*{re.escape(phrase)}\s*[:,-]?\s*", "", text_to_type, flags=re.IGNORECASE)
        text_to_type = text_to_type.strip()
        if not text_to_type:
            return get_response(responses, "dictation.missing_text", lang)

        _type_unicode_text(text_to_type + " ")
        return get_response(responses, "dictation.typed", lang, text=text_to_type)
    except Exception as exc:
        logger.exception("Dictation skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register voice dictation typing plugin."""
    return SkillSpec(
        name="dictation",
        description="Type spoken Tamil or English text into the active window.",
        keywords={
            "ta": ["டிக்டேஷன் மோட்", "டிக்டேஷன்", "டைப் செய்", "எழுது"],
            "tanglish": ["dictation mode", "type pannu"],
            "en": ["dictation mode", "start dictation", "type this", "dictate"],
        },
        handler=handle,
        priority=2,
    )
