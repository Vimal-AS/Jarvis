"""Auto-start on boot helpers for Windows (HKCU Run), Linux (.desktop), and macOS (LaunchAgent)."""

from __future__ import annotations

import logging
from pathlib import Path
import sys

from core.config import PROJECT_ROOT

logger = logging.getLogger("jarvis.autostart")

APP_NAME = "JARVIS"


def _python_executable(prefer_windowless: bool = True) -> Path:
    exe = Path(sys.executable)
    if prefer_windowless and sys.platform == "win32":
        pyw = exe.with_name("pythonw.exe")
        if pyw.exists():
            return pyw
    return exe


def _launch_command() -> str:
    py_exe = _python_executable(prefer_windowless=True)
    main_py = PROJECT_ROOT / "main.py"
    return f'"{py_exe}" "{main_py}" --gui --no-browser'


def is_autostart_enabled() -> bool:
    """Return True if JARVIS is registered to start automatically at login."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_READ,
            ) as key:
                val, _ = winreg.QueryValueEx(key, APP_NAME)
                return bool(val)
        except FileNotFoundError:
            return False
        except Exception:
            return False
    if sys.platform == "darwin":
        return (Path.home() / "Library" / "LaunchAgents" / "com.jarvis.assistant.plist").exists()
    return (Path.home() / ".config" / "autostart" / "jarvis.desktop").exists()


def enable_autostart() -> tuple[bool, str]:
    """Register JARVIS to start automatically on user login."""
    try:
        if sys.platform == "win32":
            import winreg

            cmd = _launch_command()
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            logger.info("Enabled Windows auto-start: %s", cmd)
            return True, f"Windows auto-start enabled: {cmd}"

        if sys.platform == "darwin":
            plist_path = Path.home() / "Library" / "LaunchAgents" / "com.jarvis.assistant.plist"
            plist_path.parent.mkdir(parents=True, exist_ok=True)
            py_exe = _python_executable(prefer_windowless=False)
            main_py = PROJECT_ROOT / "main.py"
            plist_path.write_text(
                f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.jarvis.assistant</string>
  <key>ProgramArguments</key><array>
    <string>{py_exe}</string><string>{main_py}</string><string>--gui</string><string>--no-browser</string>
  </array>
  <key>RunAtLoad</key><true/>
</dict></plist>
""",
                encoding="utf-8",
            )
            return True, f"macOS LaunchAgent written to {plist_path}"

        desktop_path = Path.home() / ".config" / "autostart" / "jarvis.desktop"
        desktop_path.parent.mkdir(parents=True, exist_ok=True)
        desktop_path.write_text(
            f"[Desktop Entry]\nType=Application\nName=JARVIS\nExec={_launch_command()}\nX-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
        return True, f"Linux autostart desktop entry written to {desktop_path}"
    except Exception as exc:
        logger.exception("Failed enabling auto-start: %s", exc)
        return False, str(exc)


def disable_autostart() -> tuple[bool, str]:
    """Remove JARVIS auto-start registration."""
    try:
        if sys.platform == "win32":
            import winreg

            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
            return True, "Windows auto-start removed."

        if sys.platform == "darwin":
            plist_path = Path.home() / "Library" / "LaunchAgents" / "com.jarvis.assistant.plist"
            if plist_path.exists():
                plist_path.unlink()
            return True, "macOS LaunchAgent removed."

        desktop_path = Path.home() / ".config" / "autostart" / "jarvis.desktop"
        if desktop_path.exists():
            desktop_path.unlink()
        return True, "Linux autostart entry removed."
    except Exception as exc:
        logger.exception("Failed disabling auto-start: %s", exc)
        return False, str(exc)
