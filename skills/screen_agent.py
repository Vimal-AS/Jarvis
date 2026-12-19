"""Screen-Click & Visual Error Agent using EasyOCR (Tamil & English) + pyautogui + Ollama."""

from __future__ import annotations

import logging
import re
from typing import Any

from PIL import ImageGrab
import pyautogui

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.screen_agent")

_OCR_READER: Any = None


def _get_reader() -> Any:
    global _OCR_READER
    if _OCR_READER is None:
        import easyocr

        _OCR_READER = easyocr.Reader(["ta", "en"], gpu=False)
    return _OCR_READER


def _extract_click_target(query: str) -> str:
    cleaned = query.strip()
    for phrase in (
        "click on button", "click button", "click on", "click the", "click",
        "button-ஐ click செய்", "பட்டனை கிளிக் செய்", "கிளிக் செய்", "அழுத்து", "click pannu",
    ):
        cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip(" .,:-'\"")


def _find_text_center(target: str, detections: list[Any]) -> tuple[int, int] | None:
    target_l = target.lower()
    best: tuple[int, int, int] | None = None  # (score, cx, cy)
    for bbox, text, conf in detections:
        txt_l = str(text).strip().lower()
        if not txt_l or conf < 0.25:
            continue
        score = 0
        if target_l == txt_l:
            score = 100
        elif target_l in txt_l:
            score = 60
        elif txt_l in target_l and len(txt_l) >= 3:
            score = 40
        if score > 0:
            xs = [pt[0] for pt in bbox]
            ys = [pt[1] for pt in bbox]
            cx = int(sum(xs) / len(xs))
            cy = int(sum(ys) / len(ys))
            if best is None or score > best[0]:
                best = (score, cx, cy)
    return (best[1], best[2]) if best else None


def handle(query: str, context: dict[str, Any]) -> str:
    """Click a visible button/label on screen or read and explain a screen error."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")
    lowered = query.lower()

    try:
        # 1. Explain screen error
        if any(w in lowered for w in ("error", "பிழை", "fix this", "debug screen")):
            import numpy as np

            img = ImageGrab.grab()
            detections = _get_reader().readtext(np.array(img), detail=0)
            screen_text = " ".join(str(t).strip() for t in detections if str(t).strip())
            if not screen_text:
                return get_response(responses, "screen_agent.no_error_text", lang)

            if brain is not None:
                prompt = (
                    f"Read this screen text, identify any error message, and suggest a 1-2 sentence fix in "
                    f"{'natural spoken Tamil' if lang == 'ta' else 'English'}:\n\n{screen_text[:2500]}"
                )
                reply, _ = brain.respond(prompt, lang=lang)
                if reply and "ollama" not in reply.lower() and "ஓலாமா" not in reply:
                    return reply

            preview = screen_text[:220] + ("..." if len(screen_text) > 220 else "")
            return get_response(responses, "vision.ocr_result", lang, text=preview)

        # 2. Find & click text/button on screen
        target = _extract_click_target(query)
        if not target:
            return get_response(responses, "screen_agent.missing_target", lang)

        import numpy as np

        img = ImageGrab.grab()
        detections = _get_reader().readtext(np.array(img), detail=1)
        pos = _find_text_center(target, detections)
        if pos is None:
            return get_response(responses, "screen_agent.not_found", lang, target=target)

        pyautogui.click(pos[0], pos[1])
        return get_response(responses, "screen_agent.clicked", lang, target=target)
    except Exception as exc:
        logger.exception("Screen agent failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the Screen-Click & Visual Error Agent plugin."""
    return SkillSpec(
        name="screen_agent",
        description="Click visible buttons/labels on screen via OCR or read and explain screen errors.",
        keywords={
            "ta": ["கிளிக் செய்", "பட்டனை கிளிக் செய்", "திரையில் உள்ள பிழை", "பிழையை விளக்கு"],
            "tanglish": ["click pannu", "button click pannu", "screen error enna"],
            "en": [
                "click on", "click button", "click", "explain screen error",
                "read screen error", "fix this error", "debug screen",
            ],
        },
        handler=handle,
        priority=3,
    )
