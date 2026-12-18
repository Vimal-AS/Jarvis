"""Speech-to-text, wake word ('Jarvis' / 'Hey Jarvis'), and push-to-talk listener."""

from __future__ import annotations

import io
import logging
import queue
import tempfile
import threading
import time
from typing import Any, Callable
import wave

import numpy as np
import sounddevice as sd
import speech_recognition as sr

logger = logging.getLogger("jarvis.listener")

SAMPLE_RATE = 16000
CHANNELS = 1
OWW_CHUNK_SAMPLES = 1280  # 80ms @ 16kHz expected by openwakeword


class Listener:
    """Handles microphone capture, Google STT, faster-whisper offline fallback, wake word, and PTT."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        stt_cfg = cfg.get("stt", {})
        wake_cfg = cfg.get("wake_word", {})

        self.tamil_locale: str = stt_cfg.get("tamil_locale", "ta-IN")
        self.english_locale: str = stt_cfg.get("english_locale", "en-IN")
        self.whisper_model_size: str = stt_cfg.get("whisper_model", "medium")
        self.whisper_device: str = stt_cfg.get("whisper_device", "auto")
        self.whisper_compute: str = stt_cfg.get("whisper_compute", "int8")
        self.listen_timeout: int = int(stt_cfg.get("listen_timeout", 6))
        self.phrase_time_limit: int = int(stt_cfg.get("phrase_time_limit", 12))

        self.wake_phrase: str = wake_cfg.get("phrase", "hey_jarvis")
        self.wake_threshold: float = float(wake_cfg.get("threshold", 0.5))
        self.ptt_hotkey: str = wake_cfg.get("ptt_hotkey", "ctrl+space")

        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = int(stt_cfg.get("energy_threshold", 300))
        self.recognizer.dynamic_energy_threshold = bool(stt_cfg.get("dynamic_energy", True))
        self.recognizer.pause_threshold = 0.8

        self._whisper_model: Any = None
        self._oww_model: Any = None
        self._muted = False
        self._on_level: Callable[[float], None] | None = None
        self._on_state_change: Callable[[str], None] | None = None

    def set_muted(self, muted: bool) -> None:
        self._muted = muted

    @property
    def is_muted(self) -> bool:
        return self._muted

    def set_callbacks(
        self,
        on_state: Callable[[str], None] | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> None:
        self._on_state_change = on_state
        self._on_level = on_level

    def _emit_state(self, state: str) -> None:
        if self._on_state_change:
            self._on_state_change(state)

    def _capture_audio_sr(self) -> sr.AudioData | None:
        """Capture a single spoken utterance via PyAudio or sounddevice fallback."""
        try:
            with sr.Microphone(sample_rate=SAMPLE_RATE) as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.3)
                audio = self.recognizer.listen(
                    source,
                    timeout=self.listen_timeout,
                    phrase_time_limit=self.phrase_time_limit,
                )
                return audio
        except sr.WaitTimeoutError:
            return None
        except (OSError, AttributeError) as exc:
            logger.debug("PyAudio capture unavailable (%s); falling back to sounddevice.", exc)
            return self._capture_audio_sounddevice(duration_limit=self.phrase_time_limit)

    def _capture_audio_sounddevice(
        self,
        duration_limit: float = 6.0,
        silence_duration: float = 1.0,
        threshold: float = 0.015,
    ) -> sr.AudioData | None:
        """Capture microphone audio using sounddevice with simple energy VAD."""
        frames: list[np.ndarray] = []
        heard_speech = False
        silence_chunks = 0
        chunk_sec = 0.1
        chunk_samples = int(SAMPLE_RATE * chunk_sec)
        max_chunks = int(duration_limit / chunk_sec)
        max_silence_chunks = int(silence_duration / chunk_sec)
        wait_timeout_chunks = int(self.listen_timeout / chunk_sec)

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16") as stream:
            for idx in range(max_chunks):
                data, _ = stream.read(chunk_samples)
                pcm = data.copy().reshape(-1)
                rms = float(np.sqrt(np.mean((pcm.astype(np.float32) / 32768.0) ** 2)))
                if self._on_level:
                    self._on_level(min(1.0, rms * 8.0))

                if rms >= threshold:
                    heard_speech = True
                    silence_chunks = 0
                    frames.append(pcm)
                elif heard_speech:
                    frames.append(pcm)
                    silence_chunks += 1
                    if silence_chunks >= max_silence_chunks:
                        break
                elif idx >= wait_timeout_chunks:
                    break

        if not heard_speech or not frames:
            return None

        pcm_all = np.concatenate(frames).astype(np.int16)
        return sr.AudioData(pcm_all.tobytes(), SAMPLE_RATE, 2)

    def record_fixed_seconds(self, seconds: float = 5.0) -> sr.AudioData:
        """Record a fixed duration from the microphone (used by tamil_test.py)."""
        num_samples = int(seconds * SAMPLE_RATE)
        recording = sd.rec(num_samples, samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16")
        sd.wait()
        return sr.AudioData(recording.reshape(-1).tobytes(), SAMPLE_RATE, 2)

    def transcribe(self, audio: sr.AudioData, lang: str = "ta") -> tuple[str, str]:
        """Transcribe AudioData to (text, backend_used).

        Primary: SpeechRecognition Google STT ('ta-IN' / 'en-IN').
        Fallback: faster-whisper offline ('ta' / 'en').
        """
        primary_locale = self.tamil_locale if lang == "ta" else self.english_locale
        secondary_locale = self.english_locale if lang == "ta" else self.tamil_locale

        try:
            text = self.recognizer.recognize_google(audio, language=primary_locale)
            if text and text.strip():
                return text.strip(), f"google:{primary_locale}"
        except sr.UnknownValueError:
            # Try secondary locale once so bilingual speakers can switch smoothly
            try:
                text = self.recognizer.recognize_google(audio, language=secondary_locale)
                if text and text.strip():
                    return text.strip(), f"google:{secondary_locale}"
            except (sr.UnknownValueError, sr.RequestError):
                return "", "google:unknown"
        except sr.RequestError as exc:
            logger.warning("Google STT unavailable (%s); falling back to faster-whisper.", exc)
            text = self._transcribe_whisper(audio, lang=lang)
            return text, f"faster-whisper:{self.whisper_model_size}"

        return "", "google:empty"

    def _get_whisper_model(self) -> Any:
        if self._whisper_model is None:
            from faster_whisper import WhisperModel

            logger.info(
                "Loading faster-whisper model '%s' (device=%s, compute=%s)...",
                self.whisper_model_size,
                self.whisper_device,
                self.whisper_compute,
            )
            self._whisper_model = WhisperModel(
                self.whisper_model_size,
                device=self.whisper_device,
                compute_type=self.whisper_compute,
            )
        return self._whisper_model

    def _transcribe_whisper(self, audio: sr.AudioData, lang: str = "ta") -> str:
        """Offline transcription via faster-whisper."""
        try:
            model = self._get_whisper_model()
            wav_bytes = audio.get_wav_data(convert_rate=SAMPLE_RATE, convert_width=2)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(wav_bytes)
                wav_path = tmp.name

            try:
                whisper_lang = "ta" if lang == "ta" else "en"
                segments, _ = model.transcribe(
                    wav_path,
                    language=whisper_lang,
                    beam_size=5,
                    vad_filter=True,
                )
                text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
                return text
            finally:
                try:
                    import os

                    os.remove(wav_path)
                except OSError:
                    pass
        except Exception as exc:
            logger.error("Offline faster-whisper transcription failed: %s", exc)
            return ""

    def listen_once(self, lang: str = "ta") -> tuple[str, str]:
        """Capture one utterance and return (transcribed_text, backend)."""
        if self._muted:
            time.sleep(0.2)
            return "", "muted"

        self._emit_state("listening")
        try:
            audio = self._capture_audio_sr()
            if audio is None:
                return "", "timeout"
            return self.transcribe(audio, lang=lang)
        finally:
            self._emit_state("idle")

    def _get_oww_model(self) -> Any:
        if self._oww_model is None:
            import openwakeword
            from openwakeword.model import Model

            try:
                self._oww_model = Model(wakeword_models=[self.wake_phrase], inference_framework="onnx")
            except Exception:
                logger.info("Downloading openwakeword models on first run...")
                openwakeword.utils.download_models()
                self._oww_model = Model(wakeword_models=[self.wake_phrase], inference_framework="onnx")
        return self._oww_model

    def wait_for_wake_word(self, stop_event: threading.Event | None = None) -> bool:
        """Block until 'Jarvis' / 'Hey Jarvis' wake word is detected or stop_event is set."""
        try:
            model = self._get_oww_model()
        except Exception as exc:
            logger.warning("openwakeword unavailable (%s); falling back to Ctrl+Space PTT.", exc)
            return self.wait_for_ptt(stop_event=stop_event)

        audio_q: queue.Queue[np.ndarray] = queue.Queue()

        def _callback(indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
            if not self._muted:
                audio_q.put(indata.copy().reshape(-1))

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=OWW_CHUNK_SAMPLES,
            callback=_callback,
        ):
            model.reset()
            while stop_event is None or not stop_event.is_set():
                if self._muted:
                    time.sleep(0.1)
                    continue
                try:
                    chunk = audio_q.get(timeout=0.2)
                except queue.Empty:
                    continue

                if self._on_level:
                    rms = float(np.sqrt(np.mean((chunk.astype(np.float32) / 32768.0) ** 2)))
                    self._on_level(min(1.0, rms * 8.0))

                prediction = model.predict(chunk)
                for score in prediction.values():
                    if float(score) >= self.wake_threshold:
                        model.reset()
                        logger.info("Wake word '%s' detected (score=%.2f)", self.wake_phrase, float(score))
                        return True
        return False

    def wait_for_ptt(self, stop_event: threading.Event | None = None) -> bool:
        """Block until Ctrl+Space push-to-talk hotkey is pressed."""
        from pynput import keyboard

        triggered = threading.Event()
        combo_str = "<ctrl>+<space>" if self.ptt_hotkey.lower() == "ctrl+space" else f"<{self.ptt_hotkey}>"

        def _on_activate() -> None:
            triggered.set()

        with keyboard.GlobalHotKeys({combo_str: _on_activate}):
            while not triggered.is_set():
                if stop_event is not None and stop_event.is_set():
                    return False
                time.sleep(0.05)
        return True

    def create_barge_in_watcher(
        self,
        interrupt_words: list[str],
    ) -> Callable[[threading.Event, Callable[[], None]], threading.Thread | None]:
        """Return a factory that watches for 'நிறுத்து'/'stop' voice commands or Esc key during TTS."""
        targets = {w.strip().lower() for w in interrupt_words if w.strip()}

        def _factory(done_event: threading.Event, stop_cb: Callable[[], None]) -> threading.Thread | None:
            def _watch_keys() -> None:
                try:
                    from pynput import keyboard

                    def _on_press(key: Any) -> bool | None:
                        if key == keyboard.Key.esc:
                            stop_cb()
                            return False
                        return None

                    with keyboard.Listener(on_press=_on_press) as key_listener:
                        while not done_event.is_set() and key_listener.running:
                            time.sleep(0.05)
                        key_listener.stop()
                except Exception:
                    pass

            def _check_burst(frames: list[np.ndarray]) -> bool:
                audio = sr.AudioData(
                    np.concatenate(frames).astype(np.int16).tobytes(),
                    SAMPLE_RATE,
                    2,
                )
                for loc in (self.tamil_locale, self.english_locale):
                    try:
                        heard = self.recognizer.recognize_google(audio, language=loc).lower()
                        if any(word in heard for word in targets):
                            logger.info("Voice interrupt detected: %s", heard)
                            stop_cb()
                            return True
                    except Exception:
                        continue
                return False

            def _watch_voice() -> None:
                try:
                    chunk_samples = int(SAMPLE_RATE * 0.1)
                    burst: list[np.ndarray] = []
                    with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16") as stream:
                        while not done_event.is_set():
                            data, _ = stream.read(chunk_samples)
                            pcm = data.copy().reshape(-1)
                            rms = float(np.sqrt(np.mean((pcm.astype(np.float32) / 32768.0) ** 2)))
                            if rms >= 0.045:
                                burst.append(pcm)
                                if len(burst) >= 10:
                                    hit = _check_burst(burst)
                                    burst.clear()
                                    if hit:
                                        return
                            else:
                                if len(burst) >= 4 and _check_burst(burst):
                                    return
                                burst.clear()
                except Exception:
                    pass

            key_thread = threading.Thread(target=_watch_keys, daemon=True)
            key_thread.start()
            voice_thread = threading.Thread(target=_watch_voice, daemon=True)
            voice_thread.start()
            return voice_thread

        return _factory


def wav_bytes_to_audio_data(wav_bytes: bytes) -> sr.AudioData:
    """Helper for testing or feeding raw WAV bytes into Listener.transcribe."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        return sr.AudioData(raw, wf.getframerate(), wf.getsampwidth())
