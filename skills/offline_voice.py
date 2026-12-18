"""Offline Tamil TTS helper skill: check or configure local Piper Tamil voice."""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
from typing import Any

from core.config import DATA_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.offline_voice")

VOICES_DIR = DATA_DIR / "voices"


def detect_piper_setup(cfg: dict[str, Any]) -> tuple[str, str]:
    """Return (piper_exe_path, tamil_onnx_path) from config or data/voices/ auto-discovery."""
    tts_cfg = cfg.get("tts", {})
    exe = str(tts_cfg.get("piper_exe", "") or "").strip()
    model = str(tts_cfg.get("piper_tamil_model", "") or "").strip()

    if not exe:
        local_exe = VOICES_DIR / ("piper.exe" if (VOICES_DIR / "piper.exe").exists() else "piper")
        if local_exe.exists():
            exe = str(local_exe)
        elif shutil.which("piper"):
            exe = shutil.which("piper") or ""

    if not model and VOICES_DIR.exists():
        onnx_files = sorted(VOICES_DIR.glob("*.onnx"))
        if onnx_files:
            model = str(onnx_files[0])

    return exe, model


def handle(query: str, context: dict[str, Any]) -> str:
    """Check offline Tamil Piper TTS readiness and explain setup path if missing."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})

    try:
        VOICES_DIR.mkdir(parents=True, exist_ok=True)
        exe, model = detect_piper_setup(cfg)
        if exe and model and Path(exe).exists() and Path(model).exists():
            return get_response(responses, "offline_voice.ready", lang, model=Path(model).name)
        return get_response(responses, "offline_voice.setup_guide", lang, folder=str(VOICES_DIR))
    except Exception as exc:
        logger.exception("Offline voice check failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register offline Tamil Piper TTS checker/setup plugin."""
    return SkillSpec(
        name="offline_voice",
        description="Check or guide setup for free offline Tamil Piper TTS voice models.",
        keywords={
            "ta": ["ஆஃப்லைன் தமிழ் குரல்", "ஆஃப்லைன் குரல் சோதனை"],
            "tanglish": ["offline tamil voice", "piper voice check"],
            "en": ["check offline voice", "offline tamil voice", "setup offline voice", "piper tts"],
        },
        handler=handle,
        priority=2,
    )
