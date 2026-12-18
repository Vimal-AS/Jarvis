"""System power control skill: lock, sleep, shutdown, and restart (ALWAYS confirm)."""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
from typing import Any

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.system_power")


def handle(query: str, context: dict[str, Any]) -> str:
    """Lock, sleep, shutdown, or restart the computer (with confirmation for destructive actions)."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("lock", "லாக்", "பூட்டு")):
            if sys.platform == "win32":
                ctypes.windll.user32.LockWorkStation()
            elif sys.platform == "darwin":
                subprocess.Popen(["pmset", "displaysleepnow"])
            else:
                subprocess.Popen(["xdg-screensaver", "lock"])
            return get_response(responses, "power.locked", lang)

        if any(w in lowered for w in ("restart", "reboot", "ரீஸ்டார்ட்", "மறுதொடக்கம்")):
            def _do_restart(confirm_lang: str) -> str:
                if sys.platform == "win32":
                    subprocess.Popen(["shutdown", "/r", "/t", "5"])
                else:
                    subprocess.Popen(["shutdown", "-r", "now"])
                return get_response(responses, "power.restarting", confirm_lang)

            if callable(set_pending):
                set_pending(_do_restart)
            return get_response(responses, "power.confirm_restart", lang)

        if any(w in lowered for w in ("shutdown", "shut down", "power off", "ஷட்டவுன்", "அணை")):
            def _do_shutdown(confirm_lang: str) -> str:
                if sys.platform == "win32":
                    subprocess.Popen(["shutdown", "/s", "/t", "5"])
                else:
                    subprocess.Popen(["shutdown", "-h", "now"])
                return get_response(responses, "power.shutting_down", confirm_lang)

            if callable(set_pending):
                set_pending(_do_shutdown)
            return get_response(responses, "power.confirm_shutdown", lang)

        if any(w in lowered for w in ("sleep", "ஸ்லீப்", "தூங்கு")):
            def _do_sleep(confirm_lang: str) -> str:
                if sys.platform == "win32":
                    subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
                elif sys.platform == "darwin":
                    subprocess.Popen(["pmset", "sleepnow"])
                else:
                    subprocess.Popen(["systemctl", "suspend"])
                return get_response(responses, "power.sleeping", confirm_lang)

            if callable(set_pending):
                set_pending(_do_sleep)
            return get_response(responses, "power.confirm_sleep", lang)

        return get_response(responses, "system.error_generic", lang)
    except Exception as exc:
        logger.exception("System power skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register system power control plugin."""
    return SkillSpec(
        name="system_power",
        description="Lock, sleep, restart, or shut down the computer (always confirms restart/shutdown/sleep).",
        keywords={
            "ta": ["கணினியைப் பூட்டு", "திரையைப் பூட்டு", "ஸ்லீப்", "ஷட்டவுன்", "ரீஸ்டார்ட்", "மறுதொடக்கம்"],
            "tanglish": ["laptop lock pannu", "shutdown pannu", "restart pannu", "sleep podu"],
            "en": ["lock screen", "lock computer", "sleep mode", "put to sleep", "shutdown", "shut down", "restart computer", "reboot"],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
