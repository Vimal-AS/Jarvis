"""Proactive background system monitor for battery, CPU/RAM spikes, and network status."""

from __future__ import annotations

import logging
import socket
import threading
import time
from typing import Any, Callable

import psutil

from core.lang_utils import get_response, number_to_tamil

logger = logging.getLogger("jarvis.monitor")


class ProactiveMonitor:
    """Monitors battery, CPU, RAM, and network in the background and speaks Tamil/English alerts."""

    def __init__(
        self,
        cfg: dict[str, Any],
        responses: dict[str, Any],
        speaker: Any = None,
        on_alert: Callable[[str, str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.responses = responses
        self.speaker = speaker
        self.on_alert = on_alert

        mon_cfg = cfg.get("monitor", {})
        self.enabled: bool = bool(mon_cfg.get("enabled", True))
        self.interval: int = max(15, int(mon_cfg.get("interval_seconds", 60)))
        self.low_battery: int = int(mon_cfg.get("low_battery_threshold", 20))
        self.high_cpu: int = int(mon_cfg.get("high_cpu_threshold", 92))
        self.high_ram: int = int(mon_cfg.get("high_ram_threshold", 92))

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_alerts: dict[str, float] = {}
        self._was_online: bool | None = None

    @staticmethod
    def check_internet(timeout: float = 2.0) -> bool:
        try:
            with socket.create_connection(("8.8.8.8", 53), timeout=timeout):
                return True
        except OSError:
            return False

    def _can_alert(self, key: str, cooldown: float = 600.0) -> bool:
        now = time.monotonic()
        if key not in self._last_alerts or now - self._last_alerts[key] >= cooldown:
            self._last_alerts[key] = now
            return True
        return False

    def _emit_alert(self, text: str, lang: str) -> None:
        logger.warning("Proactive Alert: %s", text)
        print(f"\n[ALERT] {text}")
        if self.on_alert:
            try:
                self.on_alert(text, lang)
            except Exception:
                pass
        if self.speaker is not None and not self.speaker.is_speaking:
            try:
                self.speaker.speak(text, lang=lang)
            except Exception:
                pass

    def check_once(self, lang: str = "ta") -> list[str]:
        """Run one health check pass and return any triggered alert messages."""
        alerts: list[str] = []

        bat = psutil.sensors_battery()
        if bat is not None and not bat.power_plugged and bat.percent <= self.low_battery:
            if self._can_alert("low_battery", cooldown=900.0):
                pct = int(round(bat.percent))
                msg = get_response(
                    self.responses,
                    "monitor.low_battery",
                    lang,
                    percent=number_to_tamil(pct) if lang == "ta" else str(pct),
                )
                alerts.append(msg)

        cpu = psutil.cpu_percent(interval=0.2)
        if cpu >= self.high_cpu and self._can_alert("high_cpu", cooldown=600.0):
            pct = int(round(cpu))
            alerts.append(
                get_response(
                    self.responses,
                    "monitor.high_cpu",
                    lang,
                    percent=number_to_tamil(pct) if lang == "ta" else str(pct),
                )
            )

        ram = psutil.virtual_memory().percent
        if ram >= self.high_ram and self._can_alert("high_ram", cooldown=600.0):
            pct = int(round(ram))
            alerts.append(
                get_response(
                    self.responses,
                    "monitor.high_ram",
                    lang,
                    percent=number_to_tamil(pct) if lang == "ta" else str(pct),
                )
            )

        online = self.check_internet()
        if self._was_online is True and not online and self._can_alert("net_down", cooldown=300.0):
            alerts.append(get_response(self.responses, "monitor.internet_lost", lang))
        elif self._was_online is False and online and self._can_alert("net_up", cooldown=120.0):
            alerts.append(get_response(self.responses, "monitor.internet_restored", lang))
        self._was_online = online

        return alerts

    def _run(self) -> None:
        default_lang = self.cfg.get("language", {}).get("default", "ta")
        self._was_online = self.check_internet()
        while not self._stop_event.wait(self.interval):
            if not self.enabled:
                continue
            try:
                for msg in self.check_once(lang=default_lang):
                    self._emit_alert(msg, default_lang)
            except Exception as exc:
                logger.debug("Monitor tick error: %s", exc)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info("Proactive background monitor started (interval=%ss).", self.interval)

    def stop(self) -> None:
        self._stop_event.set()
