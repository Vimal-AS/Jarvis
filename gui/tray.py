"""System tray icon controller using pystray and Pillow."""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable
import webbrowser

from PIL import Image, ImageDraw
import pystray

from gui.autostart import disable_autostart, enable_autostart, is_autostart_enabled

logger = logging.getLogger("jarvis.tray")


def create_reactor_icon(size: int = 64) -> Image.Image:
    """Render a glowing cyan Arc Reactor icon scaled cleanly to any size."""
    img = Image.new("RGBA", (size, size), (3, 8, 18, 255))
    draw = ImageDraw.Draw(img)

    pad = max(2, int(size * 0.06))
    w1 = max(2, int(size * 0.07))
    draw.ellipse((pad, pad, size - pad, size - pad), outline=(0, 229, 255, 255), width=w1)

    pad2 = max(4, int(size * 0.20))
    w2 = max(1, int(size * 0.05))
    draw.ellipse((pad2, pad2, size - pad2, size - pad2), outline=(0, 140, 255, 255), width=w2)

    pad3 = max(6, int(size * 0.34))
    draw.ellipse((pad3, pad3, size - pad3, size - pad3), fill=(0, 229, 255, 255))
    return img


class JarvisTray:
    """Manages the Windows/macOS/Linux system tray icon for JARVIS."""

    def __init__(
        self,
        hud_url: str,
        listener: Any,
        speaker: Any,
        router: Any,
        hud_server: Any = None,
        on_exit: Callable[[], None] | None = None,
    ) -> None:
        self.hud_url = hud_url
        self.listener = listener
        self.speaker = speaker
        self.router = router
        self.hud_server = hud_server
        self.on_exit = on_exit
        self._icon: pystray.Icon | None = None

    def _open_hud(self, icon: Any = None, item: Any = None) -> None:
        from gui.app_window import open_app_window

        open_app_window(self.hud_url)

    def _toggle_mute(self, icon: Any = None, item: Any = None) -> None:
        self.listener.set_muted(not self.listener.is_muted)
        if self.hud_server is not None:
            self.hud_server.set_state(self.hud_server._state)

    def _stop_speech(self, icon: Any = None, item: Any = None) -> None:
        self.speaker.stop()

    def _toggle_lang(self, icon: Any = None, item: Any = None) -> None:
        self.router.active_lang = "en" if self.router.active_lang == "ta" else "ta"
        if self.hud_server is not None:
            self.hud_server.set_state(self.hud_server._state)

    def _toggle_autostart(self, icon: Any = None, item: Any = None) -> None:
        if is_autostart_enabled():
            disable_autostart()
        else:
            enable_autostart()

    def _exit_app(self, icon: Any = None, item: Any = None) -> None:
        if self._icon is not None:
            self._icon.stop()
        if self.on_exit is not None:
            self.on_exit()

    def start_background(self) -> threading.Thread:
        """Start the pystray icon in a background daemon thread."""
        menu = pystray.Menu(
            pystray.MenuItem("Open JARVIS HUD", self._open_hud, default=True),
            pystray.MenuItem(
                "Mute Microphone",
                self._toggle_mute,
                checked=lambda item: bool(self.listener.is_muted),
            ),
            pystray.MenuItem("Stop Speaking (நிறுத்து)", self._stop_speech),
            pystray.MenuItem(
                lambda item: f"Language: {'தமிழ் (TA)' if self.router.active_lang == 'ta' else 'English (EN)'}",
                self._toggle_lang,
            ),
            pystray.MenuItem(
                "Auto-Start on Boot",
                self._toggle_autostart,
                checked=lambda item: is_autostart_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit JARVIS", self._exit_app),
        )
        self._icon = pystray.Icon(
            "JARVIS",
            create_reactor_icon(),
            "JARVIS Tamil Voice Assistant",
            menu,
        )
        thread = threading.Thread(target=self._icon.run, daemon=True)
        thread.start()
        logger.info("System tray icon started.")
        return thread

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
