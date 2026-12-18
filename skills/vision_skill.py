"""Free/local vision skill: Tamil+English OCR (easyocr) and Ollama llava screen description."""

from __future__ import annotations

import base64
import io
import logging
from typing import Any

from PIL import Image, ImageGrab
import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.vision")

_OCR_READER: Any = None


def _get_ocr_reader() -> Any:
    global _OCR_READER
    if _OCR_READER is None:
        import easyocr

        _OCR_READER = easyocr.Reader(["ta", "en"], gpu=False)
    return _OCR_READER


def _capture_camera_image() -> Image.Image | None:
    import cv2

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return None
    try:
        ret, frame = cap.read()
        if not ret or frame is None:
            return None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)
    finally:
        cap.release()


def _describe_with_llava(img: Image.Image, cfg: dict[str, Any], lang: str) -> str:
    llm_cfg = cfg.get("llm", {})
    ollama_url = str(llm_cfg.get("ollama_url", "http://localhost:11434")).rstrip("/")
    vision_model = str(llm_cfg.get("vision_model", "llava"))

    buf = io.BytesIO()
    img.thumbnail((1024, 1024))
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    prompt = (
        "Describe what is on this screen in 1-2 short natural Tamil sentences, calling the user 'சார்'."
        if lang == "ta"
        else "Describe what is on this screen in 1-2 concise sentences, calling the user 'Sir'."
    )
    resp = requests.post(
        f"{ollama_url}/api/chat",
        json={
            "model": vision_model,
            "messages": [{"role": "user", "content": prompt, "images": [b64]}],
            "stream": False,
        },
        timeout=45,
    )
    resp.raise_for_status()
    return str(resp.json().get("message", {}).get("content", "")).strip()


def _run_ocr(img: Image.Image) -> str:
    import numpy as np

    reader = _get_ocr_reader()
    results = reader.readtext(np.array(img), detail=0)
    return " ".join(str(r).strip() for r in results if str(r).strip())


def handle(query: str, context: dict[str, Any]) -> str:
    """Perform local OCR (Tamil/English) or describe the screen using Ollama vision (llava)."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    lowered = query.lower()

    try:
        use_camera = any(w in lowered for w in ("camera", "webcam", "கேமரா"))
        if use_camera:
            img = _capture_camera_image()
            if img is None:
                return get_response(responses, "hardware.camera_unavailable", lang)
        else:
            img = ImageGrab.grab()

        wants_ocr = any(w in lowered for w in ("ocr", "read text", "read screen", "எழுத்தை படி", "திரையைப் படி"))
        if not wants_ocr:
            try:
                desc = _describe_with_llava(img, cfg, lang)
                if desc:
                    return desc
            except Exception as exc:
                logger.info("Ollama vision model unavailable (%s); falling back to EasyOCR.", exc)

        text = _run_ocr(img)
        if not text:
            return get_response(responses, "vision.no_text", lang)
        preview = text[:260] + ("..." if len(text) > 260 else "")
        return get_response(responses, "vision.ocr_result", lang, text=preview)
    except Exception as exc:
        logger.exception("Vision skill failed: %s", exc)
        return get_response(responses, "vision.error", lang)


def register() -> SkillSpec:
    """Register local OCR and screen vision plugin."""
    return SkillSpec(
        name="vision",
        description="Read text from screen/camera via EasyOCR (Tamil & English) or describe screen via Ollama llava.",
        keywords={
            "ta": ["திரையில் என்ன இருக்கிறது", "திரையைப் படி", "எழுத்தை படி", "கேமரா எழுத்து"],
            "tanglish": ["screen la enna irukku", "screen padi"],
            "en": ["what's on my screen", "what is on my screen", "describe my screen", "ocr", "read screen", "read camera text"],
        },
        handler=handle,
        priority=3,
    )
