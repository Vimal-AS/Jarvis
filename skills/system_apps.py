"""System apps & files skill: open/close any app or folder, find files, empty recycle bin."""

from __future__ import annotations

import ctypes
import logging
import os
from pathlib import Path
import re
import shutil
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
    "code": ("code", "Code.exe"),
    "cmd": ("cmd.exe", "cmd.exe"),
    "command prompt": ("cmd.exe", "cmd.exe"),
    "terminal": ("wt.exe", "WindowsTerminal.exe"),
    "powershell": ("powershell.exe", "powershell.exe"),
    "task manager": ("taskmgr.exe", "Taskmgr.exe"),
    "explorer": ("explorer.exe", "explorer.exe"),
    "file explorer": ("explorer.exe", "explorer.exe"),
    "settings": ("ms-settings:", "SystemSettings.exe"),
    "camera": ("microsoft.windows.camera:", "WindowsCamera.exe"),
    "spotify": ("spotify:", "Spotify.exe"),
    "vlc": ("vlc.exe", "vlc.exe"),
    "word": ("winword.exe", "WINWORD.EXE"),
    "excel": ("excel.exe", "EXCEL.EXE"),
    "powerpoint": ("powerpnt.exe", "POWERPNT.EXE"),
    "discord": ("discord", "Discord.exe"),
    "telegram": ("telegram", "Telegram.exe"),
    "whatsapp": ("whatsapp:", "WhatsApp.exe"),
}

_PROTECTED_PROCS = {
    "explorer.exe", "system", "csrss.exe", "winlogon.exe", "svchost.exe",
    "lsass.exe", "services.exe", "smss.exe", "dwm.exe",
}

FOLDER_MAP: dict[str, Path] = {
    "downloads": Path.home() / "Downloads",
    "டவுன்லோட்ஸ்": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "ஆவணங்கள்": Path.home() / "Documents",
    "desktop": Path.home() / "Desktop",
    "டெஸ்க்டாப்": Path.home() / "Desktop",
    "pictures": Path.home() / "Pictures",
    "படங்கள்": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "இசை": Path.home() / "Music",
    "videos": Path.home() / "Videos",
    "வீடியோக்கள்": Path.home() / "Videos",
}


def _find_files(pattern: str, limit: int = 5) -> list[str]:
    roots = [
        Path.home() / "Desktop",
        Path.home() / "OneDrive" / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    ]
    hits: list[str] = []
    target = pattern.lower()
    seen: set[Path] = set()
    for root in roots:
        if not root.exists() or root in seen:
            continue
        seen.add(root)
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


def _strip_action_words(text: str, words: tuple[str, ...]) -> str:
    cleaned = text.strip()
    for w in sorted(words, key=len, reverse=True):
        if w.isascii():
            cleaned = re.sub(rf"\b{re.escape(w)}\b", " ", cleaned, flags=re.IGNORECASE)
        else:
            cleaned = re.sub(re.escape(w), " ", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip(" .,:-'\"")


def _resolve_folder(query: str) -> Path | None:
    lowered = query.lower()
    for key, path in FOLDER_MAP.items():
        if key in lowered and path.exists():
            return path

    target = _strip_action_words(
        query,
        (
            "open", "close", "folder", "directory", "the", "my", "please", "jarvis",
            "திற", "மூடு", "கோப்புறை", "போல்டர்", "open pannu", "close pannu", "thira", "moodu",
        ),
    )
    if not target:
        return None

    target_l = target.lower()
    search_roots = [
        Path.home(),
        Path.home() / "Desktop",
        Path.home() / "OneDrive" / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    ]
    for root in search_roots:
        if not root.exists():
            continue
        for child in root.iterdir():
            if child.is_dir() and target_l in child.name.lower():
                return child
    return None


def _open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def _close_folder_window(folder_name: str = "") -> int:
    """Close matching File Explorer folder window(s) without killing the desktop shell."""
    if sys.platform != "win32":
        return 0
    filter_clause = ""
    if folder_name:
        safe = folder_name.replace("'", "''").lower()
        filter_clause = f" | Where-Object {{ $_.LocationURL -like '*{safe}*' -or $_.LocationName -like '*{safe}*' }}"
    ps = (
        "$shell = New-Object -ComObject Shell.Application; "
        f"$wins = @($shell.Windows(){filter_clause}); "
        "$count = 0; foreach ($w in $wins) { try { $w.Quit(); $count++ } catch {} }; "
        "Write-Output $count"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=6,
        check=False,
    )
    out = (proc.stdout or "").strip()
    return int(out) if out.isdigit() else 0


def _find_start_menu_shortcut(app_name: str) -> Path | None:
    if sys.platform != "win32":
        return None
    target = app_name.lower()
    roots = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    for root in roots:
        if not root.exists():
            continue
        for lnk in root.rglob("*.lnk"):
            if target in lnk.stem.lower():
                return lnk
    return None


def _open_dynamic_app(app_name: str) -> bool:
    if not app_name:
        return False
    which = shutil.which(app_name)
    if which:
        subprocess.Popen([which])
        return True
    lnk = _find_start_menu_shortcut(app_name)
    if lnk is not None:
        _open_path(lnk)
        return True
    if sys.platform == "win32":
        # Windows App Paths / URI fallback
        proc = subprocess.run(
            ["cmd", "/c", "start", "", app_name],
            capture_output=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0
    return False


def _close_dynamic_app(app_name: str) -> int:
    target = app_name.lower()
    if not target:
        return 0
    killed = 0
    for proc in psutil.process_iter(["name"]):
        pname = (proc.info.get("name") or "").lower()
        if not pname or pname in _PROTECTED_PROCS:
            continue
        stem = pname[:-4] if pname.endswith(".exe") else pname
        if target == stem or target in stem:
            try:
                proc.terminate()
                killed += 1
            except Exception:
                pass
    return killed


def handle(query: str, context: dict[str, Any]) -> str:
    """Open/close any app or folder, find files, or empty recycle bin (with confirmation)."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        # 1. Empty Recycle Bin (destructive -> ALWAYS confirm)
        if any(w in lowered for w in ("recycle bin", "குப்பைத் தொட்டி", "குப்பை தொட்டி", "trash")):
            def _empty_bin(confirm_lang: str) -> str:
                if sys.platform == "win32":
                    ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
                return get_response(responses, "system_apps.bin_emptied", confirm_lang)

            if callable(set_pending):
                set_pending(_empty_bin)
            return get_response(responses, "system_apps.confirm_bin", lang)

        # 2. Find files
        if any(w in lowered for w in ("find file", "search file", "கோப்பைத் தேடு", "கோப்பு தேடு", "file thedu")):
            term = _strip_action_words(
                query,
                ("find file", "search file", "கோப்பைத் தேடு", "கோப்பு தேடு", "file thedu", "named", "called"),
            )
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

        is_close = any(w in lowered for w in ("close", "kill", "quit", "exit", "மூடு", "moodu", "close pannu"))
        is_folder_hint = any(
            w in lowered for w in ("folder", "directory", "கோப்புறை", "போல்டர்")
        ) or any(k in lowered for k in FOLDER_MAP)

        # 3. Close folder window
        if is_close and is_folder_hint:
            folder_path = _resolve_folder(query)
            folder_name = folder_path.name if folder_path else ""
            closed_count = _close_folder_window(folder_name)
            if closed_count > 0:
                return get_response(
                    responses,
                    "system_apps.folder_closed",
                    lang,
                    folder=folder_name or ("கோப்புறை" if lang == "ta" else "folder"),
                )
            return get_response(
                responses,
                "system_apps.folder_not_open",
                lang,
                folder=folder_name or ("கோப்புறை" if lang == "ta" else "folder"),
            )

        # 4. Open folder (known or searched by name)
        if is_folder_hint:
            folder_path = _resolve_folder(query)
            if folder_path is not None and folder_path.exists():
                _open_path(folder_path)
                return get_response(responses, "system_apps.folder_opened", lang, folder=folder_path.name)

        # 5. Close app (known or any running app process)
        if is_close:
            for app_name, (_, proc_name) in APP_COMMANDS.items():
                if app_name in lowered:
                    if proc_name.lower() == "explorer.exe":
                        closed = _close_folder_window("")
                        return get_response(
                            responses,
                            "system_apps.folder_closed" if closed else "system_apps.folder_not_open",
                            lang,
                            folder="File Explorer",
                        )
                    killed = 0
                    for proc in psutil.process_iter(["name"]):
                        if (proc.info.get("name") or "").lower() == proc_name.lower():
                            proc.terminate()
                            killed += 1
                    if killed:
                        return get_response(responses, "system_apps.app_closed", lang, app=app_name)
                    return get_response(responses, "system_apps.app_not_running", lang, app=app_name)

            target_app = _strip_action_words(
                query,
                ("close", "kill", "quit", "app", "application", "the", "please", "jarvis", "மூடு", "moodu", "close pannu"),
            )
            if target_app:
                killed = _close_dynamic_app(target_app)
                if killed:
                    return get_response(responses, "system_apps.app_closed", lang, app=target_app)
                return get_response(responses, "system_apps.app_not_running", lang, app=target_app)

        # 6. Open app (known or any installed Start Menu / PATH app)
        for app_name, (launch_cmd, _) in APP_COMMANDS.items():
            if app_name in lowered:
                if sys.platform == "win32":
                    subprocess.Popen(f'start "" "{launch_cmd}"', shell=True)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-a", launch_cmd])
                else:
                    subprocess.Popen([launch_cmd])
                return get_response(responses, "system_apps.app_opened", lang, app=app_name)

        target_app = _strip_action_words(
            query,
            ("open", "launch", "start", "app", "application", "the", "please", "jarvis", "திற", "thira", "open pannu"),
        )
        if target_app and _open_dynamic_app(target_app):
            return get_response(responses, "system_apps.app_opened", lang, app=target_app)

        return get_response(responses, "system_apps.app_unknown", lang)
    except Exception as exc:
        logger.exception("System apps skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register system apps, files, folders, and recycle bin plugin."""
    return SkillSpec(
        name="system_apps",
        description="Open or close any desktop app or folder, find files, or empty recycle bin.",
        keywords={
            "ta": [
                "நோட்பேட் திற", "கால்குலேட்டர் திற", "குரோம் திற",
                "கோப்புறை திற", "கோப்புறை மூடு", "போல்டர் திற", "போல்டர் மூடு",
                "கோப்பைத் தேடு", "குப்பைத் தொட்டி காலி செய்",
                "டவுன்லோட்ஸ் திற", "டெஸ்க்டாப் திற", "திற", "மூடு",
            ],
            "tanglish": [
                "app open pannu", "app close pannu", "open pannu", "close pannu",
                "file thedu", "folder thira", "folder moodu", "folder close pannu",
            ],
            "en": [
                "open notepad", "open calculator", "open chrome", "open edge", "open vscode",
                "close notepad", "close chrome", "close edge", "open downloads", "open documents",
                "open desktop", "open folder", "close folder", "find file", "empty recycle bin",
                "open app", "close app", "open", "close",
            ],
        },
        handler=handle,
        priority=1,
    )
