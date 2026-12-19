"""Email sending skill via Gmail SMTP with mandatory read-back confirmation."""

from __future__ import annotations

from email.message import EmailMessage
import logging
import re
import smtplib
from typing import Any

from core.contacts import find_contact, resolve_db_path
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.email")


def _parse_email_request(query: str, db_path: Any = None) -> tuple[str, str, str]:
    email_match = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", query)
    recipient = email_match.group(1) if email_match else ""
    contact_name = ""

    if not recipient and db_path is not None:
        contact = find_contact(db_path, query)
        if contact and contact.get("email"):
            recipient = contact["email"]
            contact_name = contact["name"]

    subject = "Message from JARVIS"
    subj_match = re.search(r"subject\s+([^,;]+?)(?:\s+(?:body|saying|message)\b|$)", query, flags=re.IGNORECASE)
    if subj_match:
        subject = subj_match.group(1).strip()

    body = query
    if email_match:
        body = body.replace(recipient, " ")
    if contact_name:
        body = re.sub(
            rf"(?i){re.escape(contact_name)}(?:\s*(?:ku|ukku|க்கு|கு))?",
            " ",
            body,
        )
    if subj_match:
        body = body.replace(subj_match.group(0), " ")
    for phrase in (
        "send an email to", "send email to", "email to", "send mail to",
        "mail to", "send email", "saying", "message", "body",
        "மின்னஞ்சல் அனுப்பு", "ஈமெயில் அனுப்பு", "மெயில் அனுப்பு", "மின்னஞ்சல்", "ஈமெயில்",
        "email anuppu", "mail anuppu", "anuppu", "nu",
    ):
        body = re.sub(re.escape(phrase), " ", body, flags=re.IGNORECASE)
    body = " ".join(body.split()).strip(" :,-'\"")
    return recipient, subject, body


def handle(query: str, context: dict[str, Any]) -> str:
    """Read back recipient, subject, and body, then send via Gmail SMTP upon confirmation."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    set_pending = context.get("set_pending_action")

    api_keys = cfg.get("api_keys", {})
    sender = str(api_keys.get("gmail_address", "") or "").strip()
    app_pw = str(api_keys.get("gmail_app_password", "") or "").strip()

    if not sender or not app_pw:
        return get_response(responses, "email.not_configured", lang)

    try:
        recipient, subject, body = _parse_email_request(query, db_path=resolve_db_path(cfg))
        if not recipient:
            return get_response(responses, "email.missing_recipient", lang)
        if not body:
            return get_response(responses, "email.missing_body", lang)

        def _do_send(confirm_lang: str) -> str:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = sender
            msg["To"] = recipient
            msg.set_content(body)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
                smtp.login(sender, app_pw)
                smtp.send_message(msg)
            return get_response(responses, "email.sent", confirm_lang, recipient=recipient)

        if callable(set_pending):
            set_pending(_do_send)
        return get_response(
            responses,
            "email.confirm",
            lang,
            recipient=recipient,
            subject=subject,
            body=body,
        )
    except Exception as exc:
        logger.exception("Email skill failed: %s", exc)
        return get_response(responses, "email.error", lang)


def register() -> SkillSpec:
    """Register the Gmail SMTP email plugin."""
    return SkillSpec(
        name="email",
        description="Send an email via Gmail SMTP after reading back for confirmation.",
        keywords={
            "ta": ["மின்னஞ்சல் அனுப்பு", "ஈமெயில் அனுப்பு", "மெயில் அனுப்பு"],
            "tanglish": ["email anuppu", "mail anuppu"],
            "en": ["send email", "send an email", "send mail", "email to"],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
