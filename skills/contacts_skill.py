"""Contacts management skill: save, list, and delete phone numbers/emails for voice messaging."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.contacts import delete_contact, list_contacts, resolve_db_path, save_contact
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.contacts")


def handle(query: str, context: dict[str, Any]) -> str:
    """Save, list, or delete personal contacts in SQLite."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    db_path = resolve_db_path(cfg)
    lowered = query.lower()

    try:
        # 1. List contacts
        if any(w in lowered for w in ("list contacts", "show contacts", "my contacts", "தொடர்புகள் பட்டியல்", "காண்டாக்ட்ஸ்")):
            items = list_contacts(db_path)
            if not items:
                return get_response(responses, "contacts.empty", lang)
            formatted = []
            for c in items:
                detail = ", ".join(x for x in (c["phone"], c["email"]) if x)
                formatted.append(f"{c['name']} ({detail})")
            return get_response(responses, "contacts.list", lang, items="; ".join(formatted))

        # 2. Delete contact
        if any(w in lowered for w in ("delete contact", "remove contact", "தொடர்பை அழி", "தொடர்பை நீக்கு")):
            name = re.sub(
                r"(delete contact|remove contact|தொடர்பை அழி|தொடர்பை நீக்கு)",
                " ",
                query,
                flags=re.IGNORECASE,
            ).strip(" :,-")
            if not name:
                return get_response(responses, "contacts.missing_name", lang)
            if delete_contact(db_path, name):
                return get_response(responses, "contacts.deleted", lang, name=name)
            return get_response(responses, "contacts.not_found", lang, name=name)

        # 3. Save contact (phone and/or email)
        email_match = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", query)
        phone_match = re.search(r"(\+?\d[\d\s-]{8,14}\d)", query)
        email_val = email_match.group(1) if email_match else ""
        phone_val = phone_match.group(1) if phone_match else ""

        if not phone_val and not email_val:
            return get_response(responses, "contacts.missing_value", lang)

        name = query
        if email_match:
            name = name.replace(email_match.group(0), " ")
        if phone_match:
            name = name.replace(phone_match.group(0), " ")
        for phrase in (
            "save contact", "add contact", "update contact", "contact",
            "number is", "email is", "phone is", "number", "phone", "email",
            "தொடர்பு சேமி", "தொடர்பு சேர்", "எண் சேமி", "எண்", "சேமி", "contact save pannu",
        ):
            name = re.sub(re.escape(phrase), " ", name, flags=re.IGNORECASE)
        name = " ".join(name.split()).strip(" :,-'\"")
        if not name:
            return get_response(responses, "contacts.missing_name", lang)

        saved = save_contact(db_path, name, phone=phone_val, email=email_val)
        detail = ", ".join(x for x in (saved["phone"], saved["email"]) if x)
        return get_response(responses, "contacts.saved", lang, name=saved["name"], detail=detail)
    except Exception as exc:
        logger.exception("Contacts skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register personal contacts book plugin."""
    return SkillSpec(
        name="contacts",
        description="Save, list, or delete personal contacts (name -> phone/email) for voice WhatsApp & Email.",
        keywords={
            "ta": ["தொடர்பு சேமி", "தொடர்பு சேர்", "தொடர்புகள் பட்டியல்", "தொடர்பை அழி", "எண் சேமி", "காண்டாக்ட்ஸ்"],
            "tanglish": ["contact save pannu", "number save pannu", "contacts kaattu"],
            "en": ["save contact", "add contact", "list contacts", "my contacts", "delete contact", "remove contact"],
        },
        handler=handle,
        priority=3,
    )
