"""Flask + Flask-SocketIO Iron Man HUD backend server."""

from __future__ import annotations

from datetime import datetime
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any

from flask import Flask, jsonify, render_template, request
from flask_socketio import SocketIO
import psutil

logger = logging.getLogger("jarvis.gui")

GUI_DIR = Path(__file__).resolve().parent


class JarvisHUDServer:
    """Bridges JARVIS core (Listener, Speaker, Router) to the web-based Arc Reactor HUD."""

    def __init__(
        self,
        cfg: dict[str, Any],
        responses: dict[str, Any],
        speaker: Any,
        listener: Any,
        router: Any,
    ) -> None:
        self.cfg = cfg
        self.responses = responses
        self.speaker = speaker
        self.listener = listener
        self.router = router

        gui_cfg = cfg.get("gui", {})
        self.host: str = str(gui_cfg.get("host", "127.0.0.1"))
        self.port: int = int(gui_cfg.get("port", 5050))

        self.app = Flask(
            __name__,
            template_folder=str(GUI_DIR / "templates"),
            static_folder=str(GUI_DIR / "static"),
        )
        self.app.config["JSON_AS_ASCII"] = False
        self.socketio = SocketIO(self.app, cors_allowed_origins="*", async_mode="threading")

        self._state = "idle"
        self._transcript: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._last_level_emit = 0.0
        self._stop_event = threading.Event()

        self._register_routes()
        self._attach_core_callbacks()

    def _attach_core_callbacks(self) -> None:
        self.speaker.set_state_callback(self.set_state)
        self.listener.set_callbacks(
            on_state=self.set_state,
            on_level=self.emit_audio_level,
        )

    def get_snapshot(self) -> dict[str, Any]:
        """Return current HUD state, transcript, and system stats."""
        cpu = int(round(psutil.cpu_percent(interval=None)))
        ram = int(round(psutil.virtual_memory().percent))
        disk_root = "C:\\" if os.name == "nt" else "/"
        disk = int(round(psutil.disk_usage(disk_root).percent))
        bat = psutil.sensors_battery()
        return {
            "state": self._state,
            "muted": bool(self.listener.is_muted),
            "lang": self.router.active_lang,
            "transcript": list(self._transcript[-40:]),
            "stats": {
                "cpu": cpu,
                "ram": ram,
                "disk": disk,
                "battery": int(round(bat.percent)) if bat else None,
                "plugged": bool(bat.power_plugged) if bat else None,
            },
        }

    def set_state(self, state: str) -> None:
        """Update assistant state ('idle', 'listening', 'thinking', 'speaking')."""
        self._state = state
        try:
            self.socketio.emit(
                "state_update",
                {
                    "state": self._state,
                    "muted": bool(self.listener.is_muted),
                    "lang": self.router.active_lang,
                },
            )
        except Exception:
            pass

    def emit_audio_level(self, level: float) -> None:
        """Throttle and broadcast live microphone RMS level (0.0..1.0)."""
        now = time.monotonic()
        if now - self._last_level_emit < 0.05:
            return
        self._last_level_emit = now
        try:
            self.socketio.emit("audio_level", {"level": round(float(level), 3)})
        except Exception:
            pass

    def add_transcript(self, sender: str, text: str, lang: str = "ta", skill: str | None = None) -> None:
        """Append a message to the HUD transcript and emit over WebSocket."""
        if not text:
            return
        entry = {
            "sender": sender,
            "text": text,
            "lang": lang,
            "skill": skill or "",
            "time": datetime.now().strftime("%H:%M:%S"),
        }
        with self._lock:
            self._transcript.append(entry)
            if len(self._transcript) > 80:
                self._transcript = self._transcript[-80:]
        try:
            self.socketio.emit("transcript_entry", entry)
        except Exception:
            pass

    def handle_text_command(self, text: str, speak_reply: bool = True) -> dict[str, Any]:
        """Process a command from the HUD text input box via Router."""
        cleaned = (text or "").strip()
        if not cleaned:
            return {"ok": False}

        self.add_transcript("user", cleaned, lang=self.router.active_lang)
        self.set_state("thinking")
        result = self.router.route(cleaned)
        self.add_transcript(
            "jarvis",
            result.reply,
            lang=result.reply_lang,
            skill=result.skill_name,
        )
        self.set_state("idle")

        if speak_reply and result.reply:
            threading.Thread(
                target=self.speaker.speak,
                args=(result.reply, result.reply_lang),
                daemon=True,
            ).start()

        return {
            "ok": True,
            "reply": result.reply,
            "lang": result.reply_lang,
            "skill": result.skill_name,
            "should_exit": result.should_exit,
        }

    def _register_routes(self) -> None:
        @self.app.route("/")
        def index() -> str:
            return render_template(
                "index.html",
                assistant_name=self.cfg.get("assistant", {}).get("name", "JARVIS"),
                city=self.cfg.get("location", {}).get("city", "Chennai"),
            )

        @self.app.route("/api/state", methods=["GET"])
        def api_state() -> Any:
            return jsonify(self.get_snapshot())

        @self.app.route("/api/command", methods=["POST"])
        def api_command() -> Any:
            data = request.get_json(silent=True) or {}
            text = str(data.get("text", ""))
            return jsonify(self.handle_text_command(text, speak_reply=True))

        @self.app.route("/api/mute", methods=["POST"])
        def api_mute() -> Any:
            new_muted = not self.listener.is_muted
            self.listener.set_muted(new_muted)
            self.set_state(self._state)
            return jsonify({"muted": new_muted})

        @self.app.route("/api/stop", methods=["POST"])
        def api_stop() -> Any:
            self.speaker.stop()
            self.set_state("idle")
            return jsonify({"stopped": True})

        @self.app.route("/api/lang", methods=["POST"])
        def api_lang() -> Any:
            self.router.active_lang = "en" if self.router.active_lang == "ta" else "ta"
            self.set_state(self._state)
            return jsonify({"lang": self.router.active_lang})

        @self.socketio.on("connect")
        def on_connect() -> None:
            self.socketio.emit("snapshot", self.get_snapshot())

        @self.socketio.on("send_command")
        def on_send_command(data: dict[str, Any]) -> None:
            text = str((data or {}).get("text", ""))
            threading.Thread(
                target=self.handle_text_command,
                args=(text, True),
                daemon=True,
            ).start()

        @self.socketio.on("toggle_mute")
        def on_toggle_mute() -> None:
            self.listener.set_muted(not self.listener.is_muted)
            self.set_state(self._state)

        @self.socketio.on("stop_speaking")
        def on_stop_speaking() -> None:
            self.speaker.stop()
            self.set_state("idle")

        @self.socketio.on("toggle_lang")
        def on_toggle_lang() -> None:
            self.router.active_lang = "en" if self.router.active_lang == "ta" else "ta"
            self.set_state(self._state)

    def _stats_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                snap = self.get_snapshot()
                self.socketio.emit("stats_update", snap["stats"])
            except Exception:
                pass
            self._stop_event.wait(2.0)

    def start_background(self) -> threading.Thread:
        """Start stats emitter and Flask-SocketIO server in background daemon threads."""
        stats_thread = threading.Thread(target=self._stats_loop, daemon=True)
        stats_thread.start()

        server_thread = threading.Thread(
            target=lambda: self.socketio.run(
                self.app,
                host=self.host,
                port=self.port,
                debug=False,
                use_reloader=False,
                allow_unsafe_werkzeug=True,
            ),
            daemon=True,
        )
        server_thread.start()
        logger.info("HUD server started at http://%s:%s", self.host, self.port)
        return server_thread

    def stop(self) -> None:
        self._stop_event.set()
