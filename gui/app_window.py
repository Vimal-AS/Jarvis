"""Open the JARVIS HUD as a standalone native-like desktop app window (Edge/Chrome --app mode)."""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
import subprocess
import sys
import webbrowser

logger = logging.getLogger("jarvis.app_window")

_WINDOWS_BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def find_app_browser() -> str | None:
    """Return path to Edge or Chrome executable if installed."""
    if sys.platform == "win32":
        for candidate in _WINDOWS_BROWSERS:
            if Path(candidate).exists():
                return candidate
        for name in ("msedge", "chrome", "chromium"):
            found = shutil.which(name)
            if found:
                return found
    elif sys.platform == "darwin":
        for app_bin in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ):
            if Path(app_bin).exists():
                return app_bin
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                return found
    return None


def open_app_window(url: str, width: int = 1280, height: int = 800) -> bool:
    """Open URL in a borderless desktop app window; falls back to default browser."""
    browser = find_app_browser()
    if browser:
        try:
            subprocess.Popen(
                [
                    browser,
                    f"--app={url}",
                    f"--window-size={width},{height}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info("Opened JARVIS desktop app window via %s", browser)
            return True
        except Exception as exc:
            logger.warning("App window launch failed (%s); falling back to browser.", exc)

    webbrowser.open(url)
    return False
