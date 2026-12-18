"""Custom voice routines / macros skill (Coding Mode, Study Mode, Work Mode, Night Mode)."""

from __future__ import annotations

import logging
from typing import Any

from core.lang_utils import get_response
from skills import SkillSpec
from skills.system_apps import handle as apps_handle
from skills.system_hardware import handle as hw_handle

logger = logging.getLogger("jarvis.skills.routines")

DEFAULT_ROUTINES: dict[str, dict[str, Any]] = {
    "coding": {"apps": ["vscode", "terminal"], "volume": 35},
    "study": {"apps": ["notepad"], "brightness": 70},
    "work": {"apps": ["chrome", "explorer"]},
    "night": {"brightness": 25, "volume": 20},
}

_ROUTINE_ALIASES = {
    "coding": ("coding mode", "கோடிங் மோட்", "code mode"),
    "study": ("study mode", "படிப்பு மோட்"),
    "work": ("work mode", "வேலை மோட்", "office mode"),
    "night": ("night mode", "இரவு மோட்", "sleep mode routine"),
}


def handle(query: str, context: dict[str, Any]) -> str:
    """Execute a multi-action routine (open apps, set volume/brightness)."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    lowered = query.lower()

    try:
        routines_cfg = {**DEFAULT_ROUTINES, **(cfg.get("routines") or {})}
        chosen = ""
        for key, aliases in _ROUTINE_ALIASES.items():
            if any(a in lowered for a in aliases):
                chosen = key
                break
        if not chosen:
            for key in routines_cfg:
                if key.lower() in lowered:
                    chosen = key
                    break

        if not chosen or chosen not in routines_cfg:
            avail = ", ".join(routines_cfg.keys())
            return get_response(responses, "routines.not_found", lang, routines=avail)

        spec = routines_cfg[chosen] or {}
        for app in spec.get("apps", []):
            try:
                apps_handle(f"open {app}", context)
            except Exception:
                pass

        if "volume" in spec:
            try:
                hw_handle(f"set volume {int(spec['volume'])}", context)
            except Exception:
                pass

        if "brightness" in spec:
            try:
                hw_handle(f"set brightness {int(spec['brightness'])}", context)
            except Exception:
                pass

        return get_response(responses, "routines.activated", lang, name=chosen)
    except Exception as exc:
        logger.exception("Routines skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register custom voice macros / routines plugin."""
    return SkillSpec(
        name="routines",
        description="Run custom multi-app/hardware routines like Coding Mode, Study Mode, Work Mode, and Night Mode.",
        keywords={
            "ta": ["கோடிங் மோட்", "படிப்பு மோட்", "வேலை மோட்", "இரவு மோட்"],
            "tanglish": ["coding mode on pannu", "study mode on pannu", "work mode on pannu", "night mode podu"],
            "en": ["coding mode", "study mode", "work mode", "night mode", "activate routine"],
        },
        handler=handle,
        priority=3,
    )
