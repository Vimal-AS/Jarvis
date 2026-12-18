"""YouTube transcript fetcher & video summarizer skill (free, no API key)."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.youtube_summary")

_YT_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})")


def _resolve_video_id(query: str) -> str:
    m = _YT_ID_RE.search(query)
    if m:
        return m.group(1)

    cleaned = re.sub(
        r"(summarize youtube video|summarize youtube|youtube summary|இந்த யூடியூப் வீடியோவை சுருக்கு|யூடியூப் வீடியோ சுருக்கு|youtube video summarize pannu)",
        " ",
        query,
        flags=re.IGNORECASE,
    )
    search_q = " ".join(cleaned.split()).strip(" :,-")
    if not search_q:
        return ""

    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}) as ydl:
        info = ydl.extract_info(f"ytsearch1:{search_q}", download=False)
        entries = (info or {}).get("entries") or []
        if entries:
            return str(entries[0].get("id", ""))
    return ""


def _fetch_transcript_text(video_id: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    try:
        fetched = api.fetch(video_id, languages=["ta", "en", "en-IN"])
    except Exception:
        transcript_list = api.list(video_id)
        first = next(iter(transcript_list))
        fetched = first.fetch()

    parts = [getattr(item, "text", "") or (item.get("text", "") if isinstance(item, dict) else "") for item in fetched]
    return " ".join(p.strip() for p in parts if p and p.strip())[:4000]


def handle(query: str, context: dict[str, Any]) -> str:
    """Fetch a YouTube video's transcript and summarize it in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")

    try:
        video_id = _resolve_video_id(query)
        if not video_id:
            return get_response(responses, "youtube_summary.missing_video", lang)

        transcript = _fetch_transcript_text(video_id)
        if not transcript:
            return get_response(responses, "youtube_summary.no_transcript", lang)

        if brain is not None:
            prompt = (
                f"Summarize this YouTube video transcript in 2-3 clear spoken "
                f"{'Tamil' if lang == 'ta' else 'English'} sentences:\n\n{transcript}"
            )
            reply, _ = brain.respond(prompt, lang=lang)
            if reply and "ollama" not in reply.lower() and "ஓலாமா" not in reply:
                return reply

        snippet = transcript[:260].rsplit(" ", 1)[0] + "..."
        return get_response(responses, "youtube_summary.summary", lang, summary=snippet)
    except Exception as exc:
        logger.exception("YouTube summarizer failed: %s", exc)
        return get_response(responses, "youtube_summary.error", lang)


def register() -> SkillSpec:
    """Register YouTube transcript summarizer plugin."""
    return SkillSpec(
        name="youtube_summary",
        description="Fetch a YouTube video transcript and summarize it in Tamil or English.",
        keywords={
            "ta": ["இந்த யூடியூப் வீடியோவை சுருக்கு", "யூடியூப் வீடியோ சுருக்கு", "வீடியோ சுருக்கு"],
            "tanglish": ["youtube video summarize pannu", "youtube summary"],
            "en": ["summarize youtube video", "summarize youtube", "youtube summary", "summarize this video"],
        },
        handler=handle,
        priority=4,
    )
