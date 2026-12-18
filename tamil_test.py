"""Phase 1 Tamil Verification Script.

Records a Tamil sentence from your microphone, prints the recognized Tamil text
in UTF-8, and speaks a natural Tamil reply via edge-tts (with offline fallback).
"""

from __future__ import annotations

import sys

from core.config import ensure_utf8_environment, load_config, load_responses, setup_logging
from core.lang_utils import get_response
from core.listener import Listener
from core.speaker import Speaker


def main() -> int:
    ensure_utf8_environment()
    cfg = load_config()
    responses = load_responses()
    setup_logging(cfg)

    speaker = Speaker(cfg, responses)
    listener = Listener(cfg)
    speaker.set_interrupt_watcher_factory(
        listener.create_barge_in_watcher(speaker.interrupt_words)
    )

    print("=" * 60)
    print("JARVIS Phase 1 — தமிழ் குரல் சோதனை (Tamil Voice Test)")
    print("=" * 60)

    prompt_ta = "வணக்கம் சார். இப்போது 5 வினாடிகள் தமிழில் ஒரு வாக்கியம் பேசுங்கள்."
    print(f"[JARVIS] {prompt_ta}")
    speaker.speak(prompt_ta, lang="ta")

    print("\n[MIC] பதிவு தொடங்கியது... (Recording 5 seconds...)")
    try:
        audio = listener.record_fixed_seconds(seconds=5.0)
    except Exception as exc:
        print(f"[ERROR] மைக்ரோஃபோன் பதிவு தோல்வியடைந்தது (Mic error): {exc}", file=sys.stderr)
        return 1

    print("[MIC] பதிவு முடிந்தது. உரையாக மாற்றுகிறது... (Transcribing...)")
    text, backend = listener.transcribe(audio, lang="ta")

    if not text:
        msg = get_response(responses, "system.not_understood", "ta")
        print(f"[RESULT] உரை கிடைக்கவில்லை ({backend})")
        print(f"[JARVIS] {msg}")
        speaker.speak(msg, lang="ta")
        return 1

    print(f"\n[RECOGNIZED ({backend})]: {text}")
    reply = f"நீங்கள் சொன்னது: {text}. தமிழ் குரல் சோதனை வெற்றிகரமாக முடிந்தது சார்!"
    print(f"[JARVIS]: {reply}\n")
    speaker.speak(reply, lang="ta")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
