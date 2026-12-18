"""WhatsApp messaging skill via pywhatkit with mandatory read-back confirmation."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.whatsapp")


def _parse_whatsapp_request(query: str) -> tuple[str, str]:
    """Extract phone number (+91...) and message text from the query."""
    phone_match = re.search(r"(\+?\d[\d\s-]{8,14}\d)", query)
    phone = re.sub(r"[\s-]", "", phone_match.group(1)) if phone_match else ""
    if phone and not phone.startswith("+") and len(phone) == 10:
        phone = f"+91{phone}"

    msg = query
    if phone_match:
        msg = msg.replace(phone_match.group(1), " ")
    for phrase in (
        "send whatsapp message to", "whatsapp message to", "send whatsapp to",
        "whatsapp to", "send whatsapp", "whatsapp", "saying", "message",
        "வாட்ஸ்அப் செய்தி அனுப்பு", "வாட்ஸ்அப் அனுப்பு", "வாட்ஸ்அப்", "அனுப்பு", "என்று",
    ):
        msg = re.sub(re.escape(phrase), " ", msg, flags=re.IGNORECASE)
    msg = " ".join(msg.split()).strip(" :,-'\"")
    return phone, msg


def handle(query: str, context: dict[str, Any]) -> str:
    """Read back WhatsApp recipient and message, then send only after user confirms."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")

    try:
        phone, message = _parse_whatsapp_request(query)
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
            return get_response(responses, "whatsapp.sent", confirm_lang, phone=phone)

        if callable(set_pending):
            set_pending(_do_send)
            return get_response(
                responses,
                "whatsapp.confirm",
                lang,
                phone=phone,
                message=message,
            )

        return get_response(responses, "whatsapp.confirm", lang, phone=phone, message=message)
    except Exception as exc:
        logger.exception("WhatsApp skill failed: %s", exc)
        return get_response(responses, "whatsapp.error", lang)


def register() -> SkillSpec:
    """Register the WhatsApp messaging plugin."""
    return SkillSpec(
        name="whatsapp",
        description="Send a WhatsApp message via pywhatkit after reading back for confirmation.",
        keywords={
            "ta": ["வாட்ஸ்அப் செய்தி", "வாட்ஸ்அப் அனுப்பு", "வாட்ஸ்அப்"],
            "tanglish": ["whatsapp anuppu", "whatsapp message podu"],
            "en": ["send whatsapp", "whatsapp message", "whatsapp to"],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
