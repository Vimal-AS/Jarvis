"""Local music player (pygame.mixer) and read-any-text-aloud skill."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
import pyperclip

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.music_player")

_PLAYLIST: list[Path] = []
_CURRENT_IDX = 0
_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac"}


def _scan_music() -> list[Path]:
    music_dir = Path.home() / "Music"
    if not music_dir.exists():
        return []
    tracks: list[Path] = []
    for p in sorted(music_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in _AUDIO_EXTS:
            tracks.append(p)
    return tracks


def _play_track(idx: int) -> Path:
    global _CURRENT_IDX
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    _CURRENT_IDX = idx % len(_PLAYLIST)
    track = _PLAYLIST[_CURRENT_IDX]
    pygame.mixer.music.load(str(track))
    pygame.mixer.music.play()
    return track


def handle(query: str, context: dict[str, Any]) -> str:
    """Control local music playback or read supplied/clipboard text aloud."""
    global _PLAYLIST
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        # 1. Read any text aloud
        if any(w in lowered for w in ("read aloud", "read this", "read clipboard aloud", "உரக்கப் படி", "சத்தமாக படி", "இதைப் படி")):
            text = query.strip()
            for phrase in ("read aloud", "read this aloud", "read this", "read clipboard aloud", "உரக்கப் படி", "சத்தமாக படி", "இதைப் படி"):
                text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
            text = " ".join(text.split()).strip(" :,-")
            if not text:
                text = (pyperclip.paste() or "").strip()
            if not text:
                return get_response(responses, "media.nothing_to_read", lang)
            return text  # Core loop speaks the returned text aloud in the active/detected language

        # 2. Music controls
        if any(w in lowered for w in ("pause music", "pause song", "இசையை நிறுத்து", "பாஸ்")):
            if pygame.mixer.get_init():
                pygame.mixer.music.pause()
            return get_response(responses, "media.paused", lang)

        if any(w in lowered for w in ("resume music", "resume song", "தொடர்", "மீண்டும் போடு")):
            if pygame.mixer.get_init():
                pygame.mixer.music.unpause()
            return get_response(responses, "media.resumed", lang)

        if any(w in lowered for w in ("stop music", "stop song", "பாட்டை நிறுத்து")):
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
            return get_response(responses, "media.stopped", lang)

        if any(w in lowered for w in ("next song", "next track", "அடுத்த பாட்டு")):
            if not _PLAYLIST:
                _PLAYLIST = _scan_music()
            if not _PLAYLIST:
                return get_response(responses, "media.no_tracks", lang)
            track = _play_track(_CURRENT_IDX + 1)
            return get_response(responses, "media.playing", lang, track=track.stem)

        # Play local music
        _PLAYLIST = _scan_music()
        if not _PLAYLIST:
            return get_response(responses, "media.no_tracks", lang)

        search_term = re.sub(
            r"(play local music|play music|local music|உள்ளூர் பாடல்|இசை போடு|பாட்டு போடு)",
            " ",
            query,
            flags=re.IGNORECASE,
        ).strip()
        idx = 0
        if search_term:
            for i, p in enumerate(_PLAYLIST):
                if search_term.lower() in p.stem.lower():
                    idx = i
                    break
        track = _play_track(idx)
        return get_response(responses, "media.playing", lang, track=track.stem)
    except Exception as exc:
        logger.exception("Music/media skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register local music player and read-aloud plugin."""
    return SkillSpec(
        name="music_player",
        description="Play/pause/next/stop local music files or read any text aloud.",
        keywords={
            "ta": [
                "இசை போடு", "உள்ளூர் பாடல்", "இசையை நிறுத்து", "அடுத்த பாட்டு",
                "பாட்டை நிறுத்து", "உரக்கப் படி", "சத்தமாக படி", "இதைப் படி",
            ],
            "tanglish": ["local pattu podu", "adutha pattu", "music niruthu", "sathama padi"],
            "en": [
                "play local music", "play music", "pause music", "resume music",
                "next song", "next track", "stop music", "read aloud", "read this",
            ],
        },
        handler=handle,
        priority=2,
    )
