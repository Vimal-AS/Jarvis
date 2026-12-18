"""Gmail IMAP unread email reader and smart reply skill (with mandatory confirmation)."""

from __future__ import annotations

import email
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parseaddr
import imaplib
import logging
import re
import smtplib
from typing import Any

from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.email_reader")


def _decode_mime(raw_val: str | None) -> str:
    if not raw_val:
        return ""
    parts = decode_header(raw_val)
    decoded: list[str] = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            decoded.append(str(chunk))
    return " ".join(decoded).strip()


def _fetch_unread(user: str, app_pw: str, limit: int = 3) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=12) as imap:
        imap.login(user, app_pw)
        imap.select("INBOX", readonly=True)
        status, data = imap.search(None, "UNSEEN")
        if status != "OK" or not data or not data[0]:
            return []
        msg_ids = data[0].split()[-limit:][::-1]
        for mid in msg_ids:
            st, msg_data = imap.fetch(mid, "(RFC822)")
            if st != "OK" or not msg_data or not msg_data[0]:
                continue
            raw_bytes = msg_data[0][1]
            if not isinstance(raw_bytes, bytes):
                continue
            msg = email.message_from_bytes(raw_bytes)
            sender_name, sender_addr = parseaddr(_decode_mime(msg.get("From")))
            subject = _decode_mime(msg.get("Subject")) or "(No Subject)"
            items.append(
                {
                    "from_name": sender_name or sender_addr,
                    "from_addr": sender_addr,
                    "subject": subject,
                }
            )
    return items


def handle(query: str, context: dict[str, Any]) -> str:
    """Read unread Gmail messages or compose a confirmed smart reply to the latest unread mail."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    brain = context.get("brain")
    set_pending = context.get("set_pending_action")

    api_keys = cfg.get("api_keys", {})
    user = str(api_keys.get("gmail_address", "") or "").strip()
    app_pw = str(api_keys.get("gmail_app_password", "") or "").strip()
    if not user or not app_pw:
        return get_response(responses, "email.not_configured", lang)

    lowered = query.lower()
    try:
        unread = _fetch_unread(user, app_pw, limit=3)
        if not unread:
            return get_response(responses, "email_reader.no_unread", lang)

        if any(w in lowered for w in ("reply", "பதில் அனுப்பு", "ரிப்ளை")):
            latest = unread[0]
            recipient = latest["from_addr"]
            subject = f"Re: {latest['subject']}"
            body = re.sub(
                r"(reply to latest email|reply email|reply|saying|பதில் அனுப்பு|ரிப்ளை)",
                " ",
                query,
                flags=re.IGNORECASE,
            ).strip(" :,-")
            if not body and brain is not None:
                body, _ = brain.respond(
                    f"Write a brief polite email reply (2 sentences, English) to '{latest['subject']}' from {latest['from_name']}.",
                    lang="en",
                )
            if not body:
                return get_response(responses, "email.missing_body", lang)

            def _do_reply(confirm_lang: str) -> str:
                msg = EmailMessage()
                msg["Subject"] = subject
                msg["From"] = user
                msg["To"] = recipient
                msg.set_content(body)
                with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
                    smtp.login(user, app_pw)
                    smtp.send_message(msg)
                return get_response(responses, "email.sent", confirm_lang, recipient=recipient)

            if callable(set_pending):
                set_pending(_do_reply)
            return get_response(
                responses,
                "email.confirm",
                lang,
                recipient=recipient,
                subject=subject,
                body=body,
            )

        lines = [f"{item['from_name']}: {item['subject']}" for item in unread]
        return get_response(
            responses,
            "email_reader.unread_list",
            lang,
            count=number_to_tamil(len(lines)) if lang == "ta" else str(len(lines)),
            items="; ".join(lines),
        )
    except Exception as exc:
        logger.exception("Email reader skill failed: %s", exc)
        return get_response(responses, "email_reader.error", lang)


def register() -> SkillSpec:
    """Register Gmail unread email reader and smart reply plugin."""
    return SkillSpec(
        name="email_reader",
        description="Read unread Gmail emails and draft/send confirmed smart replies.",
        keywords={
            "ta": ["படிக்காத மின்னஞ்சல்கள்", "புதிய மின்னஞ்சல்", "மின்னஞ்சல் படி", "மெயில் படி", "மின்னஞ்சலுக்கு பதில் அனுப்பு"],
            "tanglish": ["unread email padi", "email check pannu", "mail padi", "email reply pannu"],
            "en": ["check my emails", "check emails", "read unread emails", "unread emails", "reply to latest email"],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
