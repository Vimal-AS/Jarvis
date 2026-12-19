"""Meeting / Voice Notes Recorder & Auto-Summary skill (sounddevice + STT + Ollama)."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path
import threading
from typing import Any
import wave

import numpy as np
import sounddevice as sd
import speech_recognition as sr

from core.config import NOTES_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.meeting_notes")

SAMPLE_RATE = 16000


class MeetingRecorder:
    """Records microphone audio in the background until stop() is called."""

    def __init__(self) -> None:
        self._frames: list[np.ndarray] = []
        self._recording = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self) -> None:
        if self._recording:
            return
        self._frames = []
        self._stop_event.clear()
        self._recording = True

        def _capture() -> None:
            try:
                with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16") as stream:
                    while not self._stop_event.is_set():
                        data, _ = stream.read(1600)
                        self._frames.append(data.copy().reshape(-1))
            except Exception as exc:
                logger.warning("Meeting recorder capture stopped: %s", exc)
            finally:
                self._recording = False

        self._thread = threading.Thread(target=_capture, daemon=True)
        self._thread.start()

    def stop_and_save(self, out_path: Path) -> Path | None:
        if not self._recording and not self._frames:
            return None
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._recording = False
        if not self._frames:
            return None

        pcm = np.concatenate(self._frames).astype(np.int16)
        self._frames = []
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(pcm.tobytes())
        return out_path


_RECORDER = MeetingRecorder()


def _transcribe_wav(wav_path: Path, listener: Any, lang: str) -> str:
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        audio = sr.AudioData(raw, wf.getframerate(), wf.getsampwidth())
    if listener is not None:
        text, _ = listener.transcribe(audio, lang=lang)
        return text
    rec = sr.Recognizer()
    return rec.recognize_google(audio, language="ta-IN" if lang == "ta" else "en-IN")


def handle(query: str, context: dict[str, Any]) -> str:
    """Start or stop meeting voice recording and save transcript + summary."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    listener = context.get("listener")
    brain = context.get("brain")
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("stop recording", "stop meeting", "ரெக்கார்டிங் நிறுத்து", "பதிவு நிறுத்து")):
            if not _RECORDER.is_recording:
                return get_response(responses, "meeting.not_recording", lang)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            wav_path = NOTES_DIR / f"meeting_{stamp}.wav"
            saved_wav = _RECORDER.stop_and_save(wav_path)
            if saved_wav is None:
                return get_response(responses, "meeting.no_audio", lang)

            transcript = ""
            try:
                transcript = _transcribe_wav(saved_wav, listener, lang=lang)
            except Exception as exc:
                logger.warning("Meeting transcription failed: %s", exc)

            summary = transcript
            if transcript and brain is not None:
                prompt = (
                    f"Summarize these meeting notes into 2-3 short spoken "
                    f"{'Tamil' if lang == 'ta' else 'English'} sentences with action items:\n\n{transcript[:3500]}"
                )
                ai_sum, _ = brain.respond(prompt, lang=lang)
                if ai_sum and "ollama" not in ai_sum.lower() and "ஓலாமா" not in ai_sum:
                    summary = ai_sum

            md_path = NOTES_DIR / f"meeting_{stamp}.md"
            md_path.write_text(
                f"# Meeting Notes ({stamp})\n\n## Summary\n{summary or '(transcription unavailable)'}\n\n## Transcript\n{transcript or '(empty)'}\n",
                encoding="utf-8",
            )
            preview = (summary or str(md_path.name))[:220]
            return get_response(responses, "meeting.saved", lang, path=md_path.name, summary=preview)

        if _RECORDER.is_recording:
            return get_response(responses, "meeting.already_recording", lang)
        _RECORDER.start()
        return get_response(responses, "meeting.started", lang)
    except Exception as exc:
        logger.exception("Meeting recorder skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register Meeting / Voice Notes Recorder plugin."""
    return SkillSpec(
        name="meeting_notes",
        description="Record meetings/voice notes, transcribe in Tamil/English, and save an auto-summary.",
        keywords={
            "ta": ["மீட்டிங் ரெக்கார்ட் செய்", "ரெக்கார்டிங் தொடங்கு", "ரெக்கார்டிங் நிறுத்து", "பதிவு நிறுத்து"],
            "tanglish": ["meeting record pannu", "recording stop pannu"],
            "en": ["record meeting", "start recording", "stop recording", "stop meeting", "voice note"],
        },
        handler=handle,
        priority=3,
    )
