"""Free Telegram Mobile Remote Control skill (pure requests long-polling, no extra SDK)."""

from __future__ import annotations

from datetime import datetime
import logging
import os
import threading
import time
from typing import Any

from PIL import ImageGrab
import psutil
import requests

from core.config import NOTES_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.telegram_remote")

_BOT_INSTANCE: TelegramBotBridge | None = None


class TelegramBotBridge:
    """Background Telegram Bot API poller that executes commands on the laptop."""

    def __init__(
        self,
        token: str,
        allowed_user_id: str,
        router: Any = None,
        cfg: dict[str, Any] | None = None,
    ) -> None:
        self.token = token.strip()
        self.allowed_user_id = allowed_user_id.strip()
        self.router = router
        self.cfg = cfg or {}
        self.base_url = f"https://api.telegram.org/bot{self.token}"
        self._offset = 0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _send_message(self, chat_id: int | str, text: str) -> None:
        try:
            requests.post(
                f"{self.base_url}/sendMessage",
                json={"chat_id": chat_id, "text": text[:4000]},
                timeout=10,
            )
        except Exception as exc:
            logger.debug("Telegram sendMessage failed: %s", exc)

    def _send_screenshot(self, chat_id: int | str) -> None:
        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        shot_path = NOTES_DIR / f"tg_shot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        try:
            ImageGrab.grab().save(str(shot_path))
            with shot_path.open("rb") as fh:
                requests.post(
                    f"{self.base_url}/sendPhoto",
                    data={"chat_id": chat_id},
                    files={"photo": fh},
                    timeout=20,
                )
        except Exception as exc:
            self._send_message(chat_id, f"Screenshot failed: {exc}")
        finally:
            try:
                if shot_path.exists():
                    os.remove(shot_path)
            except OSError:
                pass

    def _handle_update(self, update: dict[str, Any]) -> None:
        msg = update.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        sender_id = str((msg.get("from") or {}).get("id", ""))
        text = str(msg.get("text") or "").strip()
        if not chat_id or not text:
            return

        if self.allowed_user_id and sender_id != self.allowed_user_id:
            logger.warning("Blocked unauthorized Telegram user id=%s", sender_id)
            return

        low = text.lower()
        if low in ("/start", "/help"):
            self._send_message(
                chat_id,
                "JARVIS Remote ready! Commands: /status, /screenshot, or send any Tamil/English command.",
            )
            return

        if low == "/status":
            cpu = int(round(psutil.cpu_percent(interval=0.2)))
            ram = int(round(psutil.virtual_memory().percent))
            bat = psutil.sensors_battery()
            bat_txt = f"{int(round(bat.percent))}%" if bat else "AC"
            self._send_message(chat_id, f"CPU: {cpu}% | RAM: {ram}% | Battery: {bat_txt}")
            return

        if low == "/screenshot":
            self._send_screenshot(chat_id)
            return

        if self.router is not None:
            result = self.router.route(text)
            self._send_message(chat_id, result.reply)
        else:
            self._send_message(chat_id, "Router unavailable right now.")

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                resp = requests.get(
                    f"{self.base_url}/getUpdates",
                    params={"offset": self._offset, "timeout": 20},
                    timeout=25,
                )
                resp.raise_for_status()
                updates = resp.json().get("result") or []
                for upd in updates:
                    self._offset = max(self._offset, int(upd.get("update_id", 0)) + 1)
                    self._handle_update(upd)
            except Exception as exc:
                logger.debug("Telegram poll error: %s", exc)
                time.sleep(3.0)

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        logger.info("Telegram remote bot polling started.")

    def stop(self) -> None:
        self._stop_event.set()


def handle(query: str, context: dict[str, Any]) -> str:
    """Start, stop, or check status of the Telegram mobile remote bot."""
    global _BOT_INSTANCE
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    lowered = query.lower()

    api_keys = cfg.get("api_keys", {})
    token = str(api_keys.get("telegram_bot_token", "") or "").strip()
    allowed_uid = str(api_keys.get("telegram_allowed_user_id", "") or "").strip()

    try:
        if any(w in lowered for w in ("stop telegram", "டெலிகிராம் நிறுத்து")):
            if _BOT_INSTANCE is not None:
                _BOT_INSTANCE.stop()
            return get_response(responses, "telegram.stopped", lang)

        if any(w in lowered for w in ("status", "நிலை")):
            running = _BOT_INSTANCE is not None and _BOT_INSTANCE.is_running
            return get_response(
                responses,
                "telegram.running" if running else "telegram.not_running",
                lang,
            )

        if not token:
            return get_response(responses, "telegram.not_configured", lang)

        router = context.get("router")
        if _BOT_INSTANCE is None or not _BOT_INSTANCE.is_running:
            _BOT_INSTANCE = TelegramBotBridge(token, allowed_uid, router=router, cfg=cfg)
            _BOT_INSTANCE.start()
        return get_response(responses, "telegram.started", lang)
    except Exception as exc:
        logger.exception("Telegram remote skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register Telegram Mobile Remote Control plugin."""
    return SkillSpec(
        name="telegram_remote",
        description="Start, stop, or check the free Telegram mobile remote control bot.",
        keywords={
            "ta": ["டெலிகிராம் தொடங்கு", "டெலிகிராம் நிறுத்து", "டெலிகிராம் நிலை"],
            "tanglish": ["telegram start pannu", "telegram stop pannu", "telegram status"],
            "en": ["start telegram bot", "start telegram", "stop telegram bot", "stop telegram", "telegram status"],
        },
        handler=handle,
        priority=3,
    )
