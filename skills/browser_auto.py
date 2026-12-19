"""Browser & web task automation skill using free Playwright (with BeautifulSoup fallback)."""

from __future__ import annotations

import logging
import re
from typing import Any
import urllib.parse
import webbrowser

import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.browser_auto")


def _extract_url(text: str) -> str:
    m = re.search(r"(https?://\S+|www\.\S+|\b[a-zA-Z0-9-]+\.(?:com|org|in|net|io|dev|ai)\b)", text)
    if not m:
        return ""
    url = m.group(1).rstrip(".,!?")
    return url if url.startswith(("http://", "https://")) else f"https://{url}"


def _fetch_rendered_text(url: str) -> tuple[str, str]:
    """Fetch page title and main text using Playwright headless Chromium or HTTP fallback."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(url, timeout=15000, wait_until="domcontentloaded")
                title = page.title() or url
                text = page.inner_text("body")
                return title.strip(), " ".join(text.split())[:3000]
            finally:
                browser.close()
    except Exception as pw_exc:
        logger.info("Playwright browser fallback to HTTP (%s)", pw_exc)
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text().strip() if soup.title else url
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = " ".join(soup.get_text(" ").split())[:3000]
        return title, text


def handle(query: str, context: dict[str, Any]) -> str:
    """Automate web lookups, extract live page content, or open top search results."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")
    lowered = query.lower()

    try:
        url = _extract_url(query)
        if url:
            title, body = _fetch_rendered_text(url)
            if not body:
                return get_response(responses, "browser_auto.empty", lang, url=url)
            if brain is not None:
                prompt = (
                    f"Extract key info or prices/highlights from '{title}' ({url}) in 2 short spoken "
                    f"{'Tamil' if lang == 'ta' else 'English'} sentences for request '{query}':\n\n{body}"
                )
                reply, _ = brain.respond(prompt, lang=lang)
                if reply and "ollama" not in reply.lower() and "ஓலாமா" not in reply:
                    return reply
            snippet = body[:240].rsplit(" ", 1)[0] + "..."
            return get_response(responses, "browser_auto.extracted", lang, title=title, summary=snippet)

        # Automated search & open top site
        topic = re.sub(
            r"(auto search|automate search|browse and open|தானாக தேடி திற|பிரவுஸ் செய்|auto browse)",
            " ",
            query,
            flags=re.IGNORECASE,
        )
        topic = " ".join(topic.split()).strip(" :,-")
        if not topic:
            return get_response(responses, "browser_auto.missing_target", lang)

        search_url = f"https://duckduckgo.com/?q={urllib.parse.quote_plus(topic)}"
        webbrowser.open(search_url)
        return get_response(responses, "browser_auto.opened_search", lang, query=topic)
    except requests.ConnectionError:
        return get_response(responses, "web_browser.offline", lang)
    except Exception as exc:
        logger.exception("Browser automation skill failed: %s", exc)
        return get_response(responses, "browser_auto.error", lang)


def register() -> SkillSpec:
    """Register browser & web task automation plugin."""
    return SkillSpec(
        name="browser_auto",
        description="Automate web page extraction (Playwright) and automated search opening.",
        keywords={
            "ta": ["வெப்சைட் தகவல் எடு", "தானாக தேடி திற", "பிரவுஸ் செய்"],
            "tanglish": ["auto browse", "website info edu", "auto search pannu"],
            "en": [
                "auto search", "automate browser", "extract from", "scrape",
                "browse and open", "check price on",
            ],
        },
        handler=handle,
        priority=3,
    )
