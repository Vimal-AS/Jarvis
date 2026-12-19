"""Voice Personal Task Agent skill: file/folder ops, organize folder, UI actions, confirmed commands."""

from __future__ import annotations

import logging
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from core.config import NOTES_DIR
from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.agent_tasks")

_BASE_LOCATIONS: dict[str, Path] = {
    "desktop": Path.home() / "Desktop",
    "டெஸ்க்டாப்": Path.home() / "Desktop",
    "documents": Path.home() / "Documents",
    "ஆவணங்கள்": Path.home() / "Documents",
    "downloads": Path.home() / "Downloads",
    "டவுன்லோட்ஸ்": Path.home() / "Downloads",
    "notes": NOTES_DIR,
}

_EXT_CATEGORIES: dict[str, set[str]] = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".xlsx", ".csv", ".pptx"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov"},
    "Audio": {".mp3", ".wav", ".ogg", ".flac"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi"},
}


def _target_dir_from_query(query: str, default: Path | None = None) -> Path:
    lowered = query.lower()
    for key, path in _BASE_LOCATIONS.items():
        if key in lowered:
            return path
    return default or (Path.home() / "Desktop")


def _safe_name(raw: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", raw).strip(" .")
    return cleaned


def _organize_folder(folder: Path) -> int:
    moved = 0
    for item in folder.iterdir():
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        target_cat = None
        for cat, exts in _EXT_CATEGORIES.items():
            if ext in exts:
                target_cat = cat
                break
        if target_cat:
            dest_dir = folder / target_cat
            dest_dir.mkdir(exist_ok=True)
            dest_file = dest_dir / item.name
            if not dest_file.exists():
                shutil.move(str(item), str(dest_file))
                moved += 1
    return moved


def handle(query: str, context: dict[str, Any]) -> str:
    """Execute voice-commanded personal laptop tasks safely."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        # 1. Voice UI navigation
        if any(w in lowered for w in ("scroll down", "கீழே ஸ்க்ரோல்", "keela scroll")):
            import pyautogui

            pyautogui.scroll(-500)
            return get_response(responses, "agent.scrolled", lang)

        if any(w in lowered for w in ("scroll up", "மேலே ஸ்க்ரோல்", "mela scroll")):
            import pyautogui

            pyautogui.scroll(500)
            return get_response(responses, "agent.scrolled", lang)

        if any(w in lowered for w in ("switch window", "next window", "அடுத்த விண்டோ")):
            import pyautogui

            pyautogui.hotkey("alt", "tab")
            return get_response(responses, "agent.window_switched", lang)

        if any(w in lowered for w in ("minimize window", "minimize", "சிறிதாக்கு")):
            if sys.platform == "win32":
                import pyautogui

                pyautogui.hotkey("win", "down")
            return get_response(responses, "agent.minimized", lang)

        if any(w in lowered for w in ("press enter", "hit enter", "என்டர் அழுத்து")):
            import pyautogui

            pyautogui.press("enter")
            return get_response(responses, "agent.enter_pressed", lang)

        # 2. Organize folder (moves files -> ALWAYS confirm)
        if any(w in lowered for w in ("organize", "sort files", "ஒழுங்குபடுத்து", "வரிசைப்படுத்து")):
            folder = _target_dir_from_query(query, default=Path.home() / "Downloads")

            def _do_organize(confirm_lang: str) -> str:
                count = _organize_folder(folder)
                return get_response(
                    responses,
                    "agent.organized",
                    confirm_lang,
                    folder=folder.name,
                    count=number_to_tamil(count) if confirm_lang == "ta" else str(count),
                )

            if callable(set_pending):
                set_pending(_do_organize)
            return get_response(responses, "agent.confirm_organize", lang, folder=folder.name)

        # 3. Create folder
        if any(w in lowered for w in ("create folder", "make folder", "new folder", "போல்டர் உருவாக்கு", "கோப்புறை உருவாக்கு")):
            base = _target_dir_from_query(query)
            cleaned = re.sub(
                r"(create folder|make folder|new folder|போல்டர் உருவாக்கு|கோப்புறை உருவாக்கு|on desktop|on documents|on downloads|in desktop|in documents|in downloads|டெஸ்க்டாப்பில்|ஆவணங்களில்|டவுன்லோட்ஸில்|named|called|என்ற)",
                " ",
                query,
                flags=re.IGNORECASE,
            )
            name = _safe_name(" ".join(cleaned.split()))
            if not name:
                return get_response(responses, "agent.missing_name", lang)
            target = base / name
            target.mkdir(parents=True, exist_ok=True)
            return get_response(responses, "agent.folder_created", lang, path=str(target))

        # 4. Create / write file
        if any(w in lowered for w in ("create file", "make file", "write file", "கோப்பு உருவாக்கு", "ஃபைல் உருவாக்கு")):
            base = _target_dir_from_query(query, default=NOTES_DIR)
            content_match = re.search(r"(?:with|saying|content)\s+(.+)$", query, flags=re.IGNORECASE)
            content = content_match.group(1).strip() if content_match else ""
            head = query[: content_match.start()] if content_match else query
            cleaned = re.sub(
                r"(create file|make file|write file|கோப்பு உருவாக்கு|ஃபைல் உருவாக்கு|on desktop|on documents|on downloads|in notes|டெஸ்க்டாப்பில்|named|called)",
                " ",
                head,
                flags=re.IGNORECASE,
            )
            name = _safe_name(" ".join(cleaned.split())) or "jarvis_note.txt"
            if "." not in name:
                name += ".txt"
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return get_response(responses, "agent.file_created", lang, path=str(target))

        # 5. Read file
        if any(w in lowered for w in ("read file", "open and read", "கோப்பைப் படி", "ஃபைல் படி")):
            cleaned = re.sub(
                r"(read file|open and read|கோப்பைப் படி|ஃபைல் படி|on desktop|on documents|on downloads|from)",
                " ",
                query,
                flags=re.IGNORECASE,
            )
            target_name = _safe_name(" ".join(cleaned.split()))
            if not target_name:
                return get_response(responses, "agent.missing_name", lang)
            for root in (NOTES_DIR, Path.home() / "Desktop", Path.home() / "Documents", Path.home() / "Downloads"):
                if not root.exists():
                    continue
                for p in root.iterdir():
                    if p.is_file() and target_name.lower() in p.name.lower():
                        text = p.read_text(encoding="utf-8", errors="replace").strip()
                        preview = text[:260] + ("..." if len(text) > 260 else "")
                        return get_response(
                            responses,
                            "agent.file_read",
                            lang,
                            name=p.name,
                            content=preview or "(empty)",
                        )
            return get_response(responses, "system_apps.file_not_found", lang, name=target_name)

        # 6. Run shell / PowerShell command (ALWAYS confirm!)
        if any(w in lowered for w in ("run command", "execute command", "powershell", "கட்டளையை இயக்கு")):
            cmd = re.sub(
                r"^(run command|execute command|run powershell|powershell|கட்டளையை இயக்கு)\s*[:,-]?\s*",
                "",
                query.strip(),
                flags=re.IGNORECASE,
            ).strip()
            if not cmd:
                return get_response(responses, "agent.missing_command", lang)

            def _do_run(confirm_lang: str) -> str:
                shell_cmd = ["powershell", "-NoProfile", "-Command", cmd] if sys.platform == "win32" else ["sh", "-c", cmd]
                proc = subprocess.run(shell_cmd, capture_output=True, text=True, timeout=20, check=False)
                out = (proc.stdout or proc.stderr or "").strip()
                preview = out[:220] + ("..." if len(out) > 220 else "")
                return get_response(
                    responses,
                    "agent.command_done",
                    confirm_lang,
                    output=preview or "Done",
                )

            if callable(set_pending):
                set_pending(_do_run)
            return get_response(responses, "agent.confirm_command", lang, cmd=cmd)

        return get_response(responses, "agent.help", lang)
    except Exception as exc:
        logger.exception("Agent tasks skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the voice-controlled personal task agent plugin."""
    return SkillSpec(
        name="agent_tasks",
        description="Create folders/files, read files, organize Downloads/Desktop, control UI (scroll/switch window), or run confirmed commands.",
        keywords={
            "ta": [
                "போல்டர் உருவாக்கு", "கோப்புறை உருவாக்கு", "கோப்பு உருவாக்கு", "ஃபைல் உருவாக்கு",
                "கோப்பைப் படி", "ஃபைல் படி", "ஒழுங்குபடுத்து", "வரிசைப்படுத்து",
                "கீழே ஸ்க்ரோல்", "மேலே ஸ்க்ரோல்", "அடுத்த விண்டோ", "என்டர் அழுத்து",
                "கட்டளையை இயக்கு",
            ],
            "tanglish": ["folder create pannu", "file create pannu", "keela scroll", "mela scroll"],
            "en": [
                "create folder", "make folder", "new folder", "create file", "write file",
                "read file", "organize downloads", "organize desktop", "sort files",
                "scroll down", "scroll up", "switch window", "minimize window",
                "press enter", "run command", "execute command",
            ],
        },
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Action to perform (folder, file, organize, UI, or command)."},
            },
        },
        handler=handle,
        priority=3,
    )
