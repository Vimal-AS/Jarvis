"""Text-to-speech module with edge-tts primary, Tamil formatting, interruption, and offline fallback."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from core.lang_utils import get_response, verbalize_tamil_numbers

logger = logging.getLogger("jarvis.speaker")


class Speaker:
    """Speaks Tamil and English responses with barge-in interruption and offline fallbacks."""

    def __init__(self, cfg: dict[str, Any], responses: dict[str, Any]) -> None:
        self.cfg = cfg
        self.responses = responses
        tts_cfg = cfg.get("tts", {})

        self.tamil_voice: str = tts_cfg.get("tamil_voice", "ta-IN-ValluvarNeural")
        self.english_voice: str = tts_cfg.get("english_voice", "en-GB-RyanNeural")
        self.rate: str = tts_cfg.get("rate", "+0%")
        self.volume: str = tts_cfg.get("volume", "+0%")
        self.pitch: str = tts_cfg.get("pitch", "+0Hz")
        self.allow_interrupt: bool = bool(tts_cfg.get("allow_interrupt", True))
        self.interrupt_words: list[str] = [
            w.lower() for w in tts_cfg.get("interrupt_words", ["நிறுத்து", "stop"])
        ]
        self.piper_exe: str = str(tts_cfg.get("piper_exe", "") or "").strip()
        self.piper_tamil_model: str = str(tts_cfg.get("piper_tamil_model", "") or "").strip()

        self._stop_event = threading.Event()
        self._speak_lock = threading.Lock()
        self._is_speaking = False
        self._mixer_ready = False
        self._pyttsx3_engine: Any = None
        self._interrupt_watcher_factory: Callable[[threading.Event, Callable[[], None]], threading.Thread | None] | None = None
        self._on_state_change: Callable[[str], None] | None = None

        self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=24000)
            self._mixer_ready = True
        except Exception as exc:
            logger.warning("pygame.mixer init failed: %s", exc)
            self._mixer_ready = False

    def set_state_callback(self, callback: Callable[[str], None] | None) -> None:
        """Register a callback invoked with 'speaking' / 'idle'."""
        self._on_state_change = callback

    def set_interrupt_watcher_factory(
        self,
        factory: Callable[[threading.Event, Callable[[], None]], threading.Thread | None] | None,
    ) -> None:
        """Attach an optional background watcher that calls stop() when 'நிறுத்து'/'stop' is heard."""
        self._interrupt_watcher_factory = factory

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def stop(self) -> None:
        """Immediately interrupt active speech playback."""
        self._stop_event.set()
        if self._mixer_ready:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except Exception:
                pass
        if self._pyttsx3_engine is not None:
            try:
                self._pyttsx3_engine.stop()
            except Exception:
                pass

    def prepare_text(self, text: str, lang: str) -> str:
        """Normalize numbers/times/dates into Tamil words when speaking Tamil."""
        cleaned = " ".join((text or "").split())
        if not cleaned:
            return ""
        if lang == "ta":
            return verbalize_tamil_numbers(cleaned)
        return cleaned

    def speak(self, text: str, lang: str = "ta", block: bool = True) -> bool:
        """Speak text in the given language ('ta' or 'en'). Returns True if spoken."""
        if not text or not text.strip():
            return False

        spoken_text = self.prepare_text(text, lang)
        voice = self.tamil_voice if lang == "ta" else self.english_voice

        with self._speak_lock:
            self._stop_event.clear()
            self._is_speaking = True
            if self._on_state_change:
                self._on_state_change("speaking")

            try:
                if self._mixer_ready:
                    try:
                        return self._speak_edge_tts(spoken_text, voice, block=block)
                    except Exception as exc:
                        logger.warning("edge-tts failed (%s); trying gTTS fallback.", exc)
                        try:
                            return self._speak_gtts(spoken_text, lang, block=block)
                        except Exception as gtts_exc:
                            logger.warning("gTTS fallback failed (%s); trying offline fallback.", gtts_exc)

                return self._speak_offline(spoken_text, lang)
            finally:
                self._is_speaking = False
                if self._on_state_change:
                    self._on_state_change("idle")

    def _play_audio_file(self, audio_path: Path, block: bool = True) -> bool:
        """Play an audio file via pygame.mixer with optional barge-in interruption."""
        try:
            pygame.mixer.music.load(str(audio_path))
            pygame.mixer.music.play()

            watcher_done = threading.Event()
            watcher_thread: threading.Thread | None = None
            if self.allow_interrupt and block and self._interrupt_watcher_factory is not None:
                try:
                    watcher_thread = self._interrupt_watcher_factory(watcher_done, self.stop)
                except Exception as exc:
                    logger.debug("Could not start interrupt watcher: %s", exc)

            if block:
                try:
                    while pygame.mixer.music.get_busy() and not self._stop_event.is_set():
                        time.sleep(0.05)
                finally:
                    watcher_done.set()
                    if watcher_thread is not None and watcher_thread.is_alive():
                        watcher_thread.join(timeout=0.5)
                    try:
                        pygame.mixer.music.stop()
                        pygame.mixer.music.unload()
                    except Exception:
                        pass
            return True
        finally:
            if block:
                try:
                    if audio_path.exists():
                        os.remove(audio_path)
                except OSError:
                    pass

    def _speak_edge_tts(self, text: str, voice: str, block: bool = True) -> bool:
        """Synthesize speech with edge-tts and play via pygame.mixer."""
        import edge_tts

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            audio_path = Path(tmp.name)

        async def _synthesize() -> None:
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=self.rate,
                volume=self.volume,
                pitch=self.pitch,
            )
            await communicate.save(str(audio_path))

        try:
            asyncio.run(_synthesize())
            if not audio_path.exists() or audio_path.stat().st_size == 0:
                raise RuntimeError("edge-tts produced empty audio")
        except Exception:
            if audio_path.exists():
                try:
                    os.remove(audio_path)
                except OSError:
                    pass
            raise

        return self._play_audio_file(audio_path, block=block)

    def _speak_gtts(self, text: str, lang: str, block: bool = True) -> bool:
        """Secondary free online TTS fallback via gTTS (Google Translate TTS)."""
        from gtts import gTTS

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            audio_path = Path(tmp.name)
        try:
            tts = gTTS(text=text, lang="ta" if lang == "ta" else "en", slow=False)
            tts.save(str(audio_path))
            if not audio_path.exists() or audio_path.stat().st_size == 0:
                raise RuntimeError("gTTS produced empty audio")
        except Exception:
            if audio_path.exists():
                try:
                    os.remove(audio_path)
                except OSError:
                    pass
            raise

        return self._play_audio_file(audio_path, block=block)

    def _speak_offline(self, text: str, lang: str) -> bool:
        """Offline TTS fallback: Piper for Tamil if configured/in data/voices, else pyttsx3 for English."""
        if lang == "ta":
            exe = self.piper_exe
            model = self.piper_tamil_model
            if not exe or not model:
                try:
                    from skills.offline_voice import detect_piper_setup

                    exe, model = detect_piper_setup(self.cfg)
                except Exception:
                    pass

            if exe and model:
                exe_path = Path(exe)
                model_path = Path(model)
                if exe_path.exists() and model_path.exists() and self._mixer_ready:
                    return self._speak_piper(text, exe_path, model_path)

            notice = get_response(self.responses, "system.offline_tamil_tts_unavailable", "ta")
            logger.warning("Offline Tamil TTS unavailable: %s", notice)
            print(f"[JARVIS] {notice}")
            return False

        return self._speak_pyttsx3(text)

    def _speak_piper(self, text: str, exe_path: Path, model_path: Path) -> bool:
        """Synthesize offline WAV using a local Piper TTS binary and Tamil ONNX voice."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            wav_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [str(exe_path), "--model", str(model_path), "--output_file", str(wav_path)],
                input=text.encode("utf-8"),
                capture_output=True,
                timeout=20,
                check=False,
            )
            if proc.returncode != 0 or not wav_path.exists() or wav_path.stat().st_size == 0:
                logger.warning("Piper TTS failed (rc=%s)", proc.returncode)
                return False

            pygame.mixer.music.load(str(wav_path))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy() and not self._stop_event.is_set():
                time.sleep(0.05)
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except Exception:
                pass
            return True
        except Exception as exc:
            logger.warning("Piper TTS error: %s", exc)
            return False
        finally:
            try:
                if wav_path.exists():
                    os.remove(wav_path)
            except OSError:
                pass

    def _speak_pyttsx3(self, text: str) -> bool:
        """Speak English text offline using pyttsx3."""
        try:
            import pyttsx3

            if self._pyttsx3_engine is None:
                self._pyttsx3_engine = pyttsx3.init()
            self._pyttsx3_engine.say(text)
            self._pyttsx3_engine.runAndWait()
            return True
        except Exception as exc:
            logger.warning("pyttsx3 offline TTS error: %s", exc)
            return False
