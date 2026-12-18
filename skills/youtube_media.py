"""YouTube video search and direct playback skill (yt-dlp / pywhatkit)."""

from __future__ import annotations

import logging
import re
from typing import Any
import webbrowser

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.youtube_media")

_STRIP_MEDIA = (
    "யூடியூபில் போடு", "யூடியூபில் பிளே செய்", "யூடியூபில்", "பாடல் போடு",
    "பாட்டு போடு", "வீடியோ போடு", "play on youtube", "play youtube video",
    "play video", "play song", "youtube la podu", "pattu podu", "paattu podu",
    "video podu", "play",
)


def _extract_media_query(text: str) -> str:
    cleaned = text.strip()
    for w in sorted(_STRIP_MEDIA, key=len, reverse=True):
        cleaned = re.sub(re.escape(w), " ", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split())


def _find_first_video_url(query: str) -> str:
    """Use yt-dlp (no download) to resolve the top YouTube video URL cleanly."""
    try:
        import yt_dlp

        ydl_opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{query}", download=False)
            entries = (info or {}).get("entries") or []
            if entries:
                vid_id = entries[0].get("id") or entries[0].get("url")
                if vid_id:
                    if str(vid_id).startswith("http"):
                        return str(vid_id)
                    return f"https://www.youtube.com/watch?v={vid_id}"
    except Exception as exc:
        logger.debug("yt-dlp lookup failed (%s); falling back to pywhatkit.", exc)
    return ""


def handle(query: str, context: dict[str, Any]) -> str:
    """Search and play a YouTube video directly in the browser."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    media_query = _extract_media_query(query)
    if not media_query:
        return get_response(responses, "youtube_media.missing_query", lang)

    try:
        video_url = _find_first_video_url(media_query)
        if video_url:
            webbrowser.open(video_url)
        else:
            import pywhatkit

            pywhatkit.playonyt(media_query)
        return get_response(responses, "youtube_media.playing", lang, query=media_query)
    except Exception as exc:
        logger.exception("YouTube media play failed: %s", exc)
        return get_response(responses, "youtube_media.error", lang)


def register() -> SkillSpec:
    """Register YouTube search & play plugin."""
    return SkillSpec(
        name="youtube_media",
        description="Search and play any video or song on YouTube.",
        keywords={
            "ta": ["பாட்டு போடு", "பாடல் போடு", "வீடியோ போடு", "யூடியூபில் போடு", "யூடியூபில் பிளே செய்"],
            "tanglish": ["pattu podu", "paattu podu", "youtube la podu", "video podu", "song podu"],
            "en": ["play on youtube", "play youtube", "play song", "play video"],
        },
        handler=handle,
        priority=3,
    )
