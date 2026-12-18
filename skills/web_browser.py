"""Web browser skill: open any website and summarize webpages."""

from __future__ import annotations

import logging
import re
from typing import Any
import webbrowser

from bs4 import BeautifulSoup
import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.web_browser")

SITE_SHORTCUTS = {
    "google": "https://www.google.com",
    "கூகுள்": "https://www.google.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "ஜிமெயில்": "https://mail.google.com",
    "wikipedia": "https://www.wikipedia.org",
    "விக்கிபீடியா": "https://ta.wikipedia.org",
    "whatsapp": "https://web.whatsapp.com",
    "வாட்ஸ்அப்": "https://web.whatsapp.com",
    "amazon": "https://www.amazon.in",
    "flipkart": "https://www.flipkart.com",
    "chatgpt": "https://chat.openai.com",
    "reddit": "https://www.reddit.com",
}


def _extract_url_or_site(text: str) -> str:
    url_match = re.search(r"(https?://\S+|www\.\S+|\b[a-zA-Z0-9-]+\.(?:com|org|in|net|io|dev|ai)\b)", text)
    if url_match:
        url = url_match.group(1).rstrip(".,!?")
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        return url

    lowered = text.lower()
    for name, url in SITE_SHORTCUTS.items():
        if name in lowered:
            return url
    return ""


def _summarize_url(url: str, lang: str, context: dict[str, Any]) -> str:
    responses = context.get("responses", {})
    resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())[:3000]
    if not text:
        return get_response(responses, "web_browser.empty_page", lang)

    brain = context.get("brain")
    if brain is not None:
        prompt = (
            f"Summarize this webpage content in 2-3 short spoken sentences"
            f"{' in Tamil' if lang == 'ta' else ''}:\n\n{text}"
        )
        summary, _ = brain.respond(prompt, lang=lang)
        return summary

    # Fallback extractive snippet if brain isn't attached
    snippet = text[:240].rsplit(" ", 1)[0] + "..."
    return get_response(responses, "web_browser.summary", lang, summary=snippet)


def handle(query: str, context: dict[str, Any]) -> str:
    """Open any website or summarize a given webpage URL."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        url = _extract_url_or_site(query)
        if any(w in lowered for w in ("summarize", "summary", "சுருக்கம்", "சுருக்கு")):
            if not url:
                return get_response(responses, "web_browser.missing_url", lang)
            return _summarize_url(url, lang, context)

        if not url:
            return get_response(responses, "web_browser.missing_site", lang)
        webbrowser.open(url)
        return get_response(responses, "web_browser.opened", lang, url=url)
    except requests.ConnectionError:
        return get_response(responses, "web_browser.offline", lang)
    except Exception as exc:
        logger.exception("Web browser skill failed: %s", exc)
        return get_response(responses, "web_browser.error", lang)


def register() -> SkillSpec:
    """Register website opener and webpage summarizer plugin."""
    return SkillSpec(
        name="web_browser",
        description="Open any website URL or summarize a webpage.",
        keywords={
            "ta": ["இணையதளம் திற", "வெப்சைட் திற", "பக்கத்தை சுருக்கு", "சுருக்கம்", "கூகுள் திற", "ஜிமெயில் திற"],
            "tanglish": ["website thira", "open pannu", "site open", "page summarize"],
            "en": ["open website", "open site", "open google", "open github", "open gmail", "summarize webpage", "summarize url"],
        },
        handler=handle,
        priority=1,
    )
