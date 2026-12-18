"""Timers, alarms, and recurring reminders powered by APScheduler with spoken alerts."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler

from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.timers_alarms")

_SCHEDULER: BackgroundScheduler | None = None


def _get_scheduler() -> BackgroundScheduler:
    global _SCHEDULER
    if _SCHEDULER is None:
        _SCHEDULER = BackgroundScheduler()
        _SCHEDULER.start()
    return _SCHEDULER


def _speak_alert(speaker: Any, responses: dict[str, Any], lang: str, label: str) -> None:
    msg = get_response(responses, "timers.alert", lang, label=label)
    print(f"\n[ALERT] {msg}")
    if speaker is not None:
        try:
            speaker.speak(msg, lang=lang)
        except Exception as exc:
            logger.warning("Could not speak timer alert: %s", exc)


def _parse_duration_seconds(text: str) -> tuple[int, str]:
    lowered = text.lower()
    total = 0
    hr = re.search(r"(\d+)\s*(?:hour|hours|hr|hrs|மணி)", lowered)
    mn = re.search(r"(\d+)\s*(?:minute|minutes|min|mins|நிமிடம்|நிமிடங்கள்)", lowered)
    sc = re.search(r"(\d+)\s*(?:second|seconds|sec|secs|வினாடி|வினாடிகள்|நொடி)", lowered)
    if hr:
        total += int(hr.group(1)) * 3600
    if mn:
        total += int(mn.group(1)) * 60
    if sc:
        total += int(sc.group(1))

    if total > 0:
        parts = []
        if hr:
            parts.append(f"{hr.group(1)} hour(s)")
        if mn:
            parts.append(f"{mn.group(1)} minute(s)")
        if sc:
            parts.append(f"{sc.group(1)} second(s)")
        return total, " ".join(parts)
    return 0, ""


def handle(query: str, context: dict[str, Any]) -> str:
    """Set a countdown timer, alarm, or recurring reminder."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    speaker = context.get("speaker")
    lowered = query.lower()

    try:
        scheduler = _get_scheduler()

        if any(w in lowered for w in ("cancel timer", "stop timer", "clear alarms", "அலாரம் நிறுத்து", "டைமர் நிறுத்து")):
            scheduler.remove_all_jobs()
            return get_response(responses, "timers.cleared", lang)

        # 1. Recurring reminder (e.g. "remind me every 30 minutes to drink water")
        if any(w in lowered for w in ("every", "தினமும்", "ஒவ்வொரு")):
            sec, label_dur = _parse_duration_seconds(query)
            if sec > 0:
                label = re.sub(r".*?(?:to|என்று)\s+", "", query, flags=re.IGNORECASE).strip() or "Reminder"
                scheduler.add_job(
                    _speak_alert,
                    "interval",
                    seconds=sec,
                    args=[speaker, responses, lang, label],
                )
                return get_response(
                    responses,
                    "timers.recurring_set",
                    lang,
                    duration=label_dur,
                    label=label,
                )

        # 2. Alarm at specific time (e.g. "alarm for 7:30 am" / "அலாரம் 7:30")
        time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|காலை|மாலை|இரவு)?", lowered)
        if any(w in lowered for w in ("alarm", "அலாரம்", "வையுங்கள்", "வை")) and time_match and not _parse_duration_seconds(query)[0]:
            hour = int(time_match.group(1))
            minute = int(time_match.group(2) or 0)
            meridiem = (time_match.group(3) or "").lower()
            if meridiem in ("pm", "மாலை", "இரவு") and hour < 12:
                hour += 12
            elif meridiem in ("am", "காலை") and hour == 12:
                hour = 0
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                now = datetime.now()
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
                time_str = target.strftime("%I:%M %p").lstrip("0")
                scheduler.add_job(
                    _speak_alert,
                    "date",
                    run_date=target,
                    args=[speaker, responses, lang, f"Alarm {time_str}"],
                )
                return get_response(responses, "timers.alarm_set", lang, time=time_str)

        # 3. Countdown timer or one-shot reminder
        seconds, dur_label = _parse_duration_seconds(query)
        if seconds <= 0:
            return get_response(responses, "timers.missing_duration", lang)

        run_at = datetime.now() + timedelta(seconds=seconds)
        label = "Timer"
        m = re.search(r"(?:to|for|என்று)\s+(.+)$", query, flags=re.IGNORECASE)
        if m and not re.match(r"^\d+", m.group(1).strip()):
            label = m.group(1).strip()

        scheduler.add_job(
            _speak_alert,
            "date",
            run_date=run_at,
            args=[speaker, responses, lang, label],
        )
        sec_ta = number_to_tamil(seconds)
        return get_response(
            responses,
            "timers.timer_set",
            lang,
            duration=dur_label,
            seconds_ta=sec_ta,
        )
    except Exception as exc:
        logger.exception("Timers/alarms skill failed: %s", exc)
        return get_response(responses, "timers.error", lang)


def register() -> SkillSpec:
    """Register timers, alarms, and recurring reminders plugin."""
    return SkillSpec(
        name="timers_alarms",
        description="Set countdown timers, alarms, and recurring spoken reminders.",
        keywords={
            "ta": ["அலாரம் வை", "அலாரம்", "டைமர்", "நினைவூட்டு", "அலாரம் நிறுத்து", "டைமர் நிறுத்து"],
            "tanglish": ["alarm vai", "timer vai", "remind pannu"],
            "en": ["set timer", "timer for", "set alarm", "alarm for", "remind me", "cancel timer"],
        },
        handler=handle,
        priority=2,
    )
