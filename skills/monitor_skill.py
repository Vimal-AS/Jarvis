"""Proactive monitor control & instant system health check skill."""

from __future__ import annotations

import logging
from typing import Any

import psutil

from core.lang_utils import get_response, number_to_tamil
from core.monitor import ProactiveMonitor
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.monitor")


def handle(query: str, context: dict[str, Any]) -> str:
    """Enable/disable background proactive alerts or run an immediate health check."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    monitor = context.get("monitor")
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("disable monitor", "stop monitor", "எச்சரிக்கை நிறுத்து")):
            if monitor is not None:
                monitor.enabled = False
            return get_response(responses, "monitor.disabled", lang)

        if any(w in lowered for w in ("enable monitor", "start monitor", "எச்சரிக்கை இயக்கு")):
            if monitor is not None:
                monitor.enabled = True
            return get_response(responses, "monitor.enabled", lang)

        online = ProactiveMonitor.check_internet()
        cpu = int(round(psutil.cpu_percent(interval=0.2)))
        ram = int(round(psutil.virtual_memory().percent))
        bat = psutil.sensors_battery()
        bat_str = (
            f"{number_to_tamil(int(round(bat.percent)))}%"
            if (bat and lang == "ta")
            else (f"{int(round(bat.percent))}%" if bat else "AC")
        )
        net_str = ("இணைப்பில் உள்ளது" if lang == "ta" else "online") if online else ("இல்லை" if lang == "ta" else "offline")
        return get_response(
            responses,
            "monitor.health_summary",
            lang,
            cpu=number_to_tamil(cpu) if lang == "ta" else str(cpu),
            ram=number_to_tamil(ram) if lang == "ta" else str(ram),
            battery=bat_str,
            net=net_str,
        )
    except Exception as exc:
        logger.exception("Monitor skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register proactive monitor control and health check plugin."""
    return SkillSpec(
        name="monitor",
        description="Toggle proactive battery/CPU/network alerts or run an instant system health check.",
        keywords={
            "ta": ["கணினி ஆரோக்கியம்", "எச்சரிக்கை இயக்கு", "எச்சரிக்கை நிறுத்து", "ஹெல்த் செக்"],
            "tanglish": ["system health check", "monitor on", "monitor off"],
            "en": ["system health", "health check", "enable monitor", "disable monitor", "stop monitor", "start monitor"],
        },
        handler=handle,
        priority=2,
    )
