"""Utilities skill: secure password generator and QR code generator."""

from __future__ import annotations

from datetime import datetime
import logging
import os
import re
import secrets
import string
from typing import Any

import pyperclip
import qrcode

from core.config import NOTES_DIR
from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.utilities")


def _generate_password(length: int = 14) -> str:
    length = max(8, min(length, 64))
    alphabet = string.ascii_letters + string.digits + "!@#$%&*-_"
    chars = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%&*-_"),
    ]
    chars.extend(secrets.choice(alphabet) for _ in range(length - 4))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def handle(query: str, context: dict[str, Any]) -> str:
    """Generate a strong random password or a QR code PNG image."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("qr", "கியூஆர்")):
            payload = query.strip()
            for phrase in (
                "generate qr code for", "create qr code for", "qr code for",
                "generate qr", "qr code", "கியூஆர் கோடு உருவாக்கு", "கியூஆர் கோடு", "qr",
            ):
                payload = re.sub(re.escape(phrase), " ", payload, flags=re.IGNORECASE)
            payload = " ".join(payload.split()).strip(" :,-")
            if not payload:
                payload = (pyperclip.paste() or "").strip()
            if not payload:
                return get_response(responses, "utilities.qr_missing", lang)

            NOTES_DIR.mkdir(parents=True, exist_ok=True)
            out_path = NOTES_DIR / f"qr_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            img = qrcode.make(payload)
            img.save(str(out_path))
            try:
                if os.name == "nt":
                    os.startfile(str(out_path))
            except Exception:
                pass
            return get_response(responses, "utilities.qr_created", lang, path=str(out_path))

        # Password generator
        len_match = re.search(r"\b(\d{1,2})\b", lowered)
        length = int(len_match.group(1)) if len_match else 14
        pw = _generate_password(length)
        try:
            pyperclip.copy(pw)
        except Exception:
            pass
        print(f"[PASSWORD] {pw}")
        return get_response(
            responses,
            "utilities.password_created",
            lang,
            length=number_to_tamil(len(pw)) if lang == "ta" else str(len(pw)),
        )
    except Exception as exc:
        logger.exception("Utilities skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register password and QR code generator plugin."""
    return SkillSpec(
        name="utilities",
        description="Generate strong passwords or QR code PNG images.",
        keywords={
            "ta": ["கடவுச்சொல் உருவாக்கு", "பாஸ்வேர்ட் உருவாக்கு", "கியூஆர் கோடு"],
            "tanglish": ["password create pannu", "qr code podu"],
            "en": ["generate password", "create password", "random password", "generate qr", "qr code"],
        },
        handler=handle,
        priority=2,
    )
