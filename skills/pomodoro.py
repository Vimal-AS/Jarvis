"""Focus / Pomodoro Timer skill with spoken Tamil & English work/break alerts."""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any

from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.pomodoro")


class PomodoroSession:
    """Tracks a single active Pomodoro focus/break cycle."""

    def __init__(self) -> None:
        self.active = False
        self.phase = "idle"
        self.end_time = 0.0
        self.work_minutes = 25
        self.break_minutes = 5
        self._cancel_event = threading.Event()

    def start(
        self,
        work_min: int,
        break_min: int,
        speaker: Any,
        responses: dict[str, Any],
        lang: str,
    ) -> None:
        self.stop()
        self._cancel_event.clear()
        self.active = True
        self.phase = "focus"
        self.work_minutes = max(1, work_min)
        self.break_minutes = max(1, break_min)
        self.end_time = time.time() + self.work_minutes * 60

        def _run() -> None:
            if self._cancel_event.wait(self.work_minutes * 60):
                return
            msg_break = get_response(
                responses,
                "pomodoro.break_start",
                lang,
                minutes=number_to_tamil(self.break_minutes) if lang == "ta" else str(self.break_minutes),
            )
            print(f"\n[POMODORO] {msg_break}")
            if speaker is not None:
                try:
                    speaker.speak(msg_break, lang=lang)
                except Exception:
                    pass

            self.phase = "break"
            self.end_time = time.time() + self.break_minutes * 60
            if self._cancel_event.wait(self.break_minutes * 60):
                return
            msg_done = get_response(responses, "pomodoro.completed", lang)
            print(f"\n[POMODORO] {msg_done}")
            if speaker is not None:
                try:
                    speaker.speak(msg_done, lang=lang)
                except Exception:
                    pass
            self.active = False
            self.phase = "idle"

        threading.Thread(target=_run, daemon=True).start()

    def stop(self) -> None:
        self._cancel_event.set()
        self.active = False
        self.phase = "idle"
        self.end_time = 0.0

    def remaining_minutes(self) -> int:
        if not self.active:
            return 0
        rem = max(0.0, self.end_time - time.time())
        return max(1, int(round(rem / 60.0))) if rem > 0 else 0


_SESSION = PomodoroSession()


def handle(query: str, context: dict[str, Any]) -> str:
    """Start, check, or stop a Pomodoro focus timer session."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    speaker = context.get("speaker")
    lowered = query.lower()

    sched_cfg = cfg.get("schedule", {})
    default_work = int(sched_cfg.get("pomodoro_minutes", 25))
    default_break = int(sched_cfg.get("break_minutes", 5))

    try:
        if any(w in lowered for w in ("stop focus", "stop pomodoro", "cancel pomodoro", "focus நிறுத்து", "போமோடோரோ நிறுத்து")):
            _SESSION.stop()
            return get_response(responses, "pomodoro.stopped", lang)

        if any(w in lowered for w in ("status", "remaining", "நிலை", "எவ்வளவு நேரம்")):
            if not _SESSION.active:
                return get_response(responses, "pomodoro.not_active", lang)
            rem = _SESSION.remaining_minutes()
            return get_response(
                responses,
                "pomodoro.status",
                lang,
                phase=_SESSION.phase,
                minutes=number_to_tamil(rem) if lang == "ta" else str(rem),
            )

        num_match = re.search(r"\b(\d{1,3})\b", lowered)
        work_min = int(num_match.group(1)) if num_match else default_work
        work_min = max(1, min(180, work_min))
        _SESSION.start(work_min, default_break, speaker, responses, lang)
        return get_response(
            responses,
            "pomodoro.started",
            lang,
            work=number_to_tamil(work_min) if lang == "ta" else str(work_min),
            brk=number_to_tamil(default_break) if lang == "ta" else str(default_break),
        )
    except Exception as exc:
        logger.exception("Pomodoro skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register Focus / Pomodoro timer plugin."""
    return SkillSpec(
        name="pomodoro",
        description="Start, check, or stop a Pomodoro focus & break timer with spoken alerts.",
        keywords={
            "ta": ["focus mode போடு", "போமோடோரோ", "கவன மோட்", "focus நிறுத்து", "போமோடோரோ நிறுத்து"],
            "tanglish": ["focus mode podu", "pomodoro start pannu", "focus mode stop"],
            "en": [
                "start focus mode", "focus mode", "start pomodoro", "pomodoro",
                "pomodoro status", "stop focus mode", "stop pomodoro",
            ],
        },
        handler=handle,
        priority=3,
    )
