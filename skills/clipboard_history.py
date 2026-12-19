"""Clipboard History & Smart Snippet Manager backed by SQLite."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Iterator

import pyperclip

from core.config import DATA_DIR
from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.clipboard_history")

_WATCHER_STARTED = False
_STOP_EVENT = threading.Event()


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS clipboard_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            yield conn
    finally:
        conn.close()


def _resolve_db_path(cfg: dict[str, Any]) -> Path:
    rel = cfg.get("database", {}).get("path", "data/jarvis.db")
    p = Path(rel)
    return p if p.is_absolute() else (DATA_DIR.parent / p)


def record_clipboard_item(db_path: Path, text: str, max_items: int = 50) -> bool:
    """Save a non-empty clipboard snippet if different from the latest entry."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    with _db(db_path) as conn:
        latest = conn.execute(
            "SELECT content FROM clipboard_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if latest and str(latest["content"]) == cleaned:
            return False
        now = datetime.now().isoformat(timespec="seconds")
        conn.execute(
            "INSERT INTO clipboard_history (content, created_at) VALUES (?, ?)",
            (cleaned, now),
        )
        conn.execute(
            """
            DELETE FROM clipboard_history
            WHERE id NOT IN (SELECT id FROM clipboard_history ORDER BY id DESC LIMIT ?)
            """,
            (max_items,),
        )
    return True


def start_clipboard_watcher(cfg: dict[str, Any], interval: float = 2.5) -> None:
    """Start a lightweight daemon thread capturing clipboard changes into SQLite."""
    global _WATCHER_STARTED
    if _WATCHER_STARTED:
        return
    _WATCHER_STARTED = True
    _STOP_EVENT.clear()
    db_path = _resolve_db_path(cfg)

    def _watch() -> None:
        while not _STOP_EVENT.wait(interval):
            try:
                content = pyperclip.paste() or ""
                if content.strip():
                    record_clipboard_item(db_path, content)
            except Exception:
                pass

    threading.Thread(target=_watch, daemon=True).start()
    logger.info("Clipboard history watcher started.")


def handle(query: str, context: dict[str, Any]) -> str:
    """List, search, or restore items from persistent clipboard history."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    db_path = _resolve_db_path(cfg)
    lowered = query.lower()

    try:
        start_clipboard_watcher(cfg)

        # Ensure current clipboard is recorded immediately
        try:
            cur = pyperclip.paste() or ""
            if cur.strip():
                record_clipboard_item(db_path, cur)
        except Exception:
            pass

        if any(w in lowered for w in ("clear clipboard history", "கிளிப்போர்டு வரலாற்றை அழி")):
            with _db(db_path) as conn:
                conn.execute("DELETE FROM clipboard_history")
            return get_response(responses, "clip_history.cleared", lang)

        # Restore/paste Nth most recent item
        idx_match = re.search(r"(?:paste|copy|restore|எண்)\s*(?:clipboard|item|number)?\s*(\d+)", lowered)
        if idx_match:
            idx = max(1, int(idx_match.group(1)))
            with _db(db_path) as conn:
                rows = conn.execute(
                    "SELECT content FROM clipboard_history ORDER BY id DESC LIMIT ?",
                    (idx,),
                ).fetchall()
            if len(rows) < idx:
                return get_response(responses, "clip_history.not_found", lang)
            chosen = str(rows[idx - 1]["content"])
            pyperclip.copy(chosen)
            preview = chosen[:120] + ("..." if len(chosen) > 120 else "")
            return get_response(responses, "clip_history.restored", lang, index=str(idx), text=preview)

        # Search history
        if any(w in lowered for w in ("search clipboard", "find clipboard", "கிளிப்போர்டு தேடு")):
            term = re.sub(
                r"(search clipboard|find clipboard|கிளிப்போர்டு தேடு)",
                " ",
                query,
                flags=re.IGNORECASE,
            ).strip()
            with _db(db_path) as conn:
                rows = conn.execute(
                    "SELECT content FROM clipboard_history WHERE LOWER(content) LIKE ? ORDER BY id DESC LIMIT 5",
                    (f"%{term.lower()}%",),
                ).fetchall()
            if not rows:
                return get_response(responses, "clip_history.not_found", lang)
            items = [f"{i + 1}. {str(r['content'])[:60]}" for i, r in enumerate(rows)]
            return get_response(responses, "clip_history.list", lang, count=str(len(items)), items="; ".join(items))

        # List recent 5
        with _db(db_path) as conn:
            rows = conn.execute(
                "SELECT content FROM clipboard_history ORDER BY id DESC LIMIT 5"
            ).fetchall()
        if not rows:
            return get_response(responses, "clip_history.empty", lang)
        items = [f"{i + 1}. {str(r['content'])[:60]}" for i, r in enumerate(rows)]
        count_val = number_to_tamil(len(items)) if lang == "ta" else str(len(items))
        return get_response(responses, "clip_history.list", lang, count=count_val, items="; ".join(items))
    except Exception as exc:
        logger.exception("Clipboard history skill failed: %s", exc)
        return get_response(responses, "clipboard.error", lang)


def register() -> SkillSpec:
    """Register Clipboard History & Smart Snippet Manager plugin."""
    return SkillSpec(
        name="clipboard_history",
        description="Save, list, search, and restore the last 50 copied clipboard snippets.",
        keywords={
            "ta": ["கிளிப்போர்டு வரலாறு", "கிளிப்போர்டு தேடு", "கிளிப்போர்டு வரலாற்றை அழி"],
            "tanglish": ["clipboard history", "clipboard history kaattu", "clipboard search pannu"],
            "en": [
                "clipboard history", "search clipboard", "find clipboard",
                "paste clipboard", "restore clipboard", "clear clipboard history",
            ],
        },
        handler=handle,
        priority=3,
    )
