"""Event list / schedule skill persisted in SQLite."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from core.config import DATA_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.events")


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    when_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            yield conn
    finally:
        conn.close()


def _resolve_db_path(context: dict[str, Any]) -> Path:
    cfg = context.get("cfg", {})
    rel = cfg.get("database", {}).get("path", "data/jarvis.db")
    p = Path(rel)
    return p if p.is_absolute() else (DATA_DIR.parent / p)


def handle(query: str, context: dict[str, Any]) -> str:
    """Add, list, or clear scheduled events."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    db_path = _resolve_db_path(context)
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("clear events", "delete events", "நிகழ்வுகளை அழி")):
            with _db(db_path) as conn:
                conn.execute("DELETE FROM events")
            return get_response(responses, "events.cleared", lang)

        if any(w in lowered for w in ("list events", "my events", "show events", "upcoming events", "நிகழ்வுகள் என்ன", "நிகழ்வுப் பட்டியல்", "events kaattu")):
            with _db(db_path) as conn:
                rows = conn.execute("SELECT title, when_text FROM events ORDER BY id ASC LIMIT 10").fetchall()
            if not rows:
                return get_response(responses, "events.empty", lang)
            items = [f"{r['title']} ({r['when_text']})" if r["when_text"] else str(r["title"]) for r in rows]
            return get_response(responses, "events.list", lang, items="; ".join(items))

        cleaned = query.strip()
        for phrase in (
            "add event", "schedule event", "new event", "event",
            "நிகழ்வு சேர்", "நிகழ்ச்சி சேர்", "நிகழ்வு", "event add pannu",
        ):
            cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
        cleaned = " ".join(cleaned.split()).strip(" :,-")
        if not cleaned:
            return get_response(responses, "events.missing_title", lang)

        now = datetime.now().isoformat(timespec="seconds")
        with _db(db_path) as conn:
            conn.execute("INSERT INTO events (title, when_text, created_at) VALUES (?, ?, ?)", (cleaned, "", now))
        return get_response(responses, "events.added", lang, title=cleaned)
    except Exception as exc:
        logger.exception("Events skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the event list plugin."""
    return SkillSpec(
        name="events",
        description="Manage a personal schedule / event list.",
        keywords={
            "ta": ["நிகழ்வு சேர்", "நிகழ்வுகள் என்ன", "நிகழ்வுப் பட்டியல்", "நிகழ்வுகளை அழி"],
            "tanglish": ["event add pannu", "events kaattu"],
            "en": ["add event", "schedule event", "list events", "my events", "upcoming events", "clear events"],
        },
        handler=handle,
        priority=2,
    )
