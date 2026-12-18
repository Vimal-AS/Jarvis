"""System apps & files skill: open/close apps, find files, open folders, empty recycle bin."""

from __future__ import annotations

import ctypes
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import psutil

from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.system_apps")

APP_COMMANDS: dict[str, tuple[str, str]] = {
    "notepad": ("notepad.exe", "notepad.exe"),
    "நோட்பேட்": ("notepad.exe", "notepad.exe"),
    "calculator": ("calc.exe", "CalculatorApp.exe"),
    "கால்குலேட்டர்": ("calc.exe", "CalculatorApp.exe"),
    "chrome": ("chrome.exe", "chrome.exe"),
    "குரோம்": ("chrome.exe", "chrome.exe"),
    "edge": ("msedge.exe", "msedge.exe"),
    "எட்ஜ்": ("msedge.exe", "msedge.exe"),
    "paint": ("mspaint.exe", "mspaint.exe"),
    "vscode": ("code", "Code.exe"),
    "vs code": ("code", "Code.exe"),
    "cmd": ("cmd.exe", "cmd.exe"),
    "terminal": ("wt.exe", "WindowsTerminal.exe"),
    "task manager": ("taskmgr.exe", "Taskmgr.exe"),
    "explorer": ("explorer.exe", "explorer.exe"),
}

FOLDER_MAP: dict[str, Path] = {
    "downloads": Path.home() / "Downloads",
    "டவுன்லோட்ஸ்": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "ஆவணங்கள்": Path.home() / "Documents",
    "desktop": Path.home() / "Desktop",
    "டெஸ்க்டாப்": Path.home() / "Desktop",
    "pictures": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "இசை": Path.home() / "Music",
}


def _find_files(pattern: str, limit: int = 5) -> list[str]:
    roots = [Path.home() / "Desktop", Path.home() / "Documents", Path.home() / "Downloads"]
    hits: list[str] = []
    target = pattern.lower()
    for root in roots:
        if not root.exists():
            continue
        for dirpath, _, filenames in os.walk(root):
            rel_depth = len(Path(dirpath).relative_to(root).parts)
            if rel_depth > 3:
                continue
            for fn in filenames:
                if target in fn.lower():
                    hits.append(str(Path(dirpath) / fn))
                    if len(hits) >= limit:
                        return hits
    return hits


def handle(query: str, context: dict[str, Any]) -> str:
    """Open/close apps, open folders, find files, or empty recycle bin (with confirmation)."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        # 1. Empty Recycle Bin (destructive -> ALWAYS confirm)
        if any(w in lowered for w in ("recycle bin", "குப்பைத் தொட்டி", "குப்பை தொட்டி", "trash")):
            def _empty_bin(confirm_lang: str) -> str:
                if sys.platform == "win32":
                    # SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4) = 7
                    ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
                return get_response(responses, "system_apps.bin_emptied", confirm_lang)

            if callable(set_pending):
                set_pending(_empty_bin)
            return get_response(responses, "system_apps.confirm_bin", lang)

        # 2. Find files
        if any(w in lowered for w in ("find file", "search file", "கோப்பைத் தேடு", "கோப்பு தேடு", "file thedu")):
            term = re.sub(
                r"(find file|search file|கோப்பைத் தேடு|கோப்பு தேடு|file thedu|named|called)",
                " ",
                query,
                flags=re.IGNORECASE,
            )
            term = " ".join(term.split()).strip(" :,-")
            if not term:
                return get_response(responses, "system_apps.missing_file", lang)
            matches = _find_files(term)
            if not matches:
                return get_response(responses, "system_apps.file_not_found", lang, name=term)
            return get_response(
                responses,
                "system_apps.files_found",
                lang,
                count=number_to_tamil(len(matches)) if lang == "ta" else str(len(matches)),
                files="; ".join(matches),
            )

        # 3. Open folder
        if any(w in lowered for w in ("folder", "கோப்புறை", "போல்டர்")) or any(
            k in lowered for k in FOLDER_MAP
        ):
            for key, folder_path in FOLDER_MAP.items():
                if key in lowered and folder_path.exists():
                    if sys.platform == "win32":
                        os.startfile(str(folder_path))
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", str(folder_path)])
                    else:
                        subprocess.Popen(["xdg-open", str(folder_path)])
                    return get_response(responses, "system_apps.folder_opened", lang, folder=folder_path.name)

        # 4. Close app
        if any(w in lowered for w in ("close ", "kill ", "மூடு", "close pannu")):
            for app_name, (_, proc_name) in APP_COMMANDS.items():
                if app_name in lowered:
                    killed = 0
                    for proc in psutil.process_iter(["name"]):
                        if (proc.info.get("name") or "").lower() == proc_name.lower():
                            proc.terminate()
                            killed += 1
                    if killed:
                        return get_response(responses, "system_apps.app_closed", lang, app=app_name)
                    return get_response(responses, "system_apps.app_not_running", lang, app=app_name)

        # 5. Open app
        for app_name, (launch_cmd, _) in APP_COMMANDS.items():
            if app_name in lowered:
                if sys.platform == "win32":
                    subprocess.Popen(f'start "" "{launch_cmd}"', shell=True)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-a", launch_cmd])
                else:
                    subprocess.Popen([launch_cmd])
                return get_response(responses, "system_apps.app_opened", lang, app=app_name)

        return get_response(responses, "system_apps.app_unknown", lang)
    except Exception as exc:
        logger.exception("System apps skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register system apps, files, folders, and recycle bin plugin."""
    return SkillSpec(
        name="system_apps",
        description="Open or close desktop apps, open folders, find files, or empty recycle bin.",
        keywords={
            "ta": [
                "நோட்பேட் திற", "கால்குலேட்டர் திற", "குரோம் திற", "மூடு",
                "கோப்புறை திற", "கோப்பைத் தேடு", "குப்பைத் தொட்டி காலி செய்",
                "டவுன்லோட்ஸ் திற", "டெஸ்க்டாப் திற",
            ],
            "tanglish": ["app open pannu", "close pannu", "file thedu", "folder thira"],
            "en": [
                "open notepad", "open calculator", "open chrome", "open edge", "open vscode",
                "close notepad", "close chrome", "close edge", "open downloads", "open documents",
                "open desktop", "find file", "empty recycle bin",
            ],
        },
        handler=handle,
        priority=2,
    )
