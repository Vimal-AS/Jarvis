"""Notes and to-do list skill backed by SQLite (data/jarvis.db) and data/notes/."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from core.config import DATA_DIR, NOTES_DIR
from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.notes_todos")


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS todos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task TEXT NOT NULL,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )
            yield conn
    finally:
        conn.close()


def get_pending_todos(db_path: Path, limit: int = 5) -> list[str]:
    """Return pending to-do task strings (used by daily_briefing)."""
    with _db(db_path) as conn:
        rows = conn.execute(
            "SELECT task FROM todos WHERE done = 0 ORDER BY id ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [str(r["task"]) for r in rows]


def _resolve_db_path(context: dict[str, Any]) -> Path:
    cfg = context.get("cfg", {})
    rel = cfg.get("database", {}).get("path", "data/jarvis.db")
    p = Path(rel)
    return p if p.is_absolute() else (DATA_DIR.parent / p)


def _strip_phrases(text: str, phrases: tuple[str, ...]) -> str:
    cleaned = text.strip()
    for p in sorted(phrases, key=len, reverse=True):
        cleaned = re.sub(re.escape(p), " ", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip(" :,-")


def handle(query: str, context: dict[str, Any]) -> str:
    """Create/list notes and manage the to-do task list."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    db_path = _resolve_db_path(context)
    lowered = query.lower()

    try:
        is_todo = any(
            w in lowered
            for w in ("todo", "to-do", "to do", "task", "பட்டியல்", "வேலை", "செய்ய வேண்டிய", "டூடூ")
        )

        # --- TO-DO LIST ---
        if is_todo:
            if any(w in lowered for w in ("list", "show", "read", "what", "பார்", "சொல்", "பட்டியல் என்ன", "kaattu", "sollu")):
                with _db(db_path) as conn:
                    rows = conn.execute(
                        "SELECT id, task FROM todos WHERE done = 0 ORDER BY id ASC"
                    ).fetchall()
                if not rows:
                    return get_response(responses, "todos.empty", lang)
                items = [f"{r['id']}. {r['task']}" for r in rows]
                return get_response(responses, "todos.list", lang, items="; ".join(items))

            if any(w in lowered for w in ("complete", "done", "finish", "mark", "முடி", "முடிந்தது", "mudinjiduchu")):
                task_text = _strip_phrases(
                    query,
                    ("complete task", "mark done", "done", "finish", "task", "todo", "முடிந்தது", "முடி"),
                )
                with _db(db_path) as conn:
                    if task_text.isdigit():
                        cur = conn.execute("UPDATE todos SET done = 1 WHERE id = ?", (int(task_text),))
                    elif task_text:
                        cur = conn.execute(
                            "UPDATE todos SET done = 1 WHERE done = 0 AND LOWER(task) LIKE ?",
                            (f"%{task_text.lower()}%",),
                        )
                    else:
                        cur = conn.execute(
                            "UPDATE todos SET done = 1 WHERE id = (SELECT MIN(id) FROM todos WHERE done = 0)"
                        )
                    if cur.rowcount == 0:
                        return get_response(responses, "todos.not_found", lang)
                return get_response(responses, "todos.completed", lang)

            task = _strip_phrases(
                query,
                (
                    "add to my to-do list", "add to todo list", "add task", "add todo",
                    "to-do", "todo", "task", "செய்ய வேண்டிய பட்டியலில் சேர்",
                    "பட்டியலில் சேர்", "வேலை சேர்", "சேர்", "add pannu",
                ),
            )
            if not task:
                return get_response(responses, "todos.missing_task", lang)
            now = datetime.now().isoformat(timespec="seconds")
            with _db(db_path) as conn:
                conn.execute("INSERT INTO todos (task, done, created_at) VALUES (?, 0, ?)", (task, now))
            return get_response(responses, "todos.added", lang, task=task)

        # --- NOTES ---
        if any(w in lowered for w in ("list notes", "read notes", "show notes", "my notes", "குறிப்புகள்", "குறிப்பைப் படி", "notes kaattu", "notes sollu")):
            with _db(db_path) as conn:
                rows = conn.execute("SELECT content FROM notes ORDER BY id DESC LIMIT 5").fetchall()
            if not rows:
                return get_response(responses, "notes.empty", lang)
            items = [str(r["content"]) for r in rows]
            return get_response(
                responses,
                "notes.list",
                lang,
                count=number_to_tamil(len(items)) if lang == "ta" else str(len(items)),
                items="; ".join(items),
            )

        note_text = _strip_phrases(
            query,
            (
                "take a note", "make a note", "add note", "save note", "write note",
                "note this", "note", "குறிப்பு எடு", "குறிப்பு எழுது", "குறிப்பு சேமி",
                "குறிப்பு", "note pannu", "note edu",
            ),
        )
        if not note_text:
            return get_response(responses, "notes.missing_text", lang)

        now = datetime.now().isoformat(timespec="seconds")
        with _db(db_path) as conn:
            conn.execute("INSERT INTO notes (content, created_at) VALUES (?, ?)", (note_text, now))

        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        notes_file = NOTES_DIR / "notes.txt"
        with notes_file.open("a", encoding="utf-8") as f:
            f.write(f"[{now}] {note_text}\n")

        return get_response(responses, "notes.saved", lang, note=note_text)
    except Exception as exc:
        logger.exception("Notes/todos skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the notes and to-do list plugin."""
    return SkillSpec(
        name="notes_todos",
        description="Take or list notes, and add, view, or complete to-do tasks.",
        keywords={
            "ta": [
                "குறிப்பு எடு", "குறிப்பு எழுது", "குறிப்புகள்", "குறிப்பு",
                "செய்ய வேண்டிய", "பட்டியலில் சேர்", "பட்டியல் என்ன", "வேலை சேர்",
            ],
            "tanglish": ["note pannu", "note edu", "notes kaattu", "todo add pannu", "task add pannu"],
            "en": [
                "take a note", "make a note", "add note", "list notes", "my notes",
                "add task", "add todo", "to-do list", "todo list", "complete task",
            ],
        },
        handler=handle,
        priority=2,
    )
