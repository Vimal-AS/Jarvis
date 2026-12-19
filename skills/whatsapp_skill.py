"""WhatsApp messaging skill via pywhatkit with contact name lookup & mandatory confirmation."""

from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import Any

from core.contacts import find_contact, normalize_phone, resolve_db_path
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.whatsapp")


def _parse_whatsapp_request(query: str, db_path: Path | None = None) -> tuple[str, str, str]:
    """Return (phone_number, display_recipient, message_text) using phone or saved contact."""
    # 1. Explicit phone number
    phone_match = re.search(r"(\+?\d[\d\s-]{8,14}\d)", query)
    if phone_match:
        phone = normalize_phone(phone_match.group(1))
        msg = query.replace(phone_match.group(1), " ")
        msg = _clean_message(msg)
        return phone, phone, msg

    # 2. Person name lookup from SQLite contacts
    if db_path is not None:
        contact = find_contact(db_path, query)
        if contact and contact.get("phone"):
            name = contact["name"]
            phone = contact["phone"]
            msg = query
            # Remove contact name (+ optional Tamil dative suffix க்கு/கு or Tanglish ku)
            msg = re.sub(
                rf"(?i){re.escape(name)}(?:\s*(?:ku|ukku|க்கு|கு))?",
                " ",
                msg,
            )
            msg = _clean_message(msg)
            return phone, f"{name} ({phone})", msg

    return "", "", ""


def _clean_message(text: str) -> str:
    msg = text
    for phrase in (
        "send whatsapp message to", "whatsapp message to", "send whatsapp to",
        "whatsapp to", "send whatsapp", "whatsapp", "saying", "message",
        "வாட்ஸ்அப் செய்தி அனுப்பு", "வாட்ஸ்அப் அனுப்பு", "வாட்ஸ்அப்", "அனுப்பு", "என்று",
        "whatsapp anuppu", "whatsapp message podu", "anuppu", "nu",
    ):
        msg = re.sub(re.escape(phrase), " ", msg, flags=re.IGNORECASE)
    return " ".join(msg.split()).strip(" :,-'\"")


def handle(query: str, context: dict[str, Any]) -> str:
    """Read back recipient (phone or saved contact) and message, then send only after confirmation."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    set_pending = context.get("set_pending_action")
    db_path = resolve_db_path(cfg)

    try:
        phone, display_to, message = _parse_whatsapp_request(query, db_path=db_path)
        if not phone:
            return get_response(responses, "whatsapp.missing_phone", lang)
        if not message:
            return get_response(responses, "whatsapp.missing_message", lang)

        def _do_send(confirm_lang: str) -> str:
            import pywhatkit

            pywhatkit.sendwhatmsg_instantly(
                phone_no=phone,
                message=message,
                wait_time=12,
                tab_close=True,
                close_time=3,
            )
            return get_response(responses, "whatsapp.sent", confirm_lang, phone=display_to)

        if callable(set_pending):
            set_pending(_do_send)
        return get_response(
            responses,
            "whatsapp.confirm",
            lang,
            phone=display_to,
            message=message,
        )
    except Exception as exc:
        logger.exception("WhatsApp skill failed: %s", exc)
        return get_response(responses, "whatsapp.error", lang)


def register() -> SkillSpec:
    """Register the WhatsApp messaging plugin."""
    return SkillSpec(
        name="whatsapp",
        description="Send a WhatsApp message to a phone number or saved contact name after reading back for confirmation.",
        keywords={
            "ta": ["வாட்ஸ்அப் செய்தி", "வாட்ஸ்அப் அனுப்பு", "வாட்ஸ்அப்"],
            "tanglish": ["whatsapp anuppu", "whatsapp message podu", "whatsapp pannu"],
            "en": ["send whatsapp", "whatsapp message", "whatsapp to", "message on whatsapp"],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
