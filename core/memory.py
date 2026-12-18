"""Persistent SQLite memory (facts, preferences) and short-term conversation context."""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Iterator

from core.config import PROJECT_ROOT

logger = logging.getLogger("jarvis.memory")

_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "in", "on", "at", "to", "of",
    "my", "your", "that", "this", "where", "what", "who", "when", "how", "do",
    "you", "remember", "did", "i", "tell", "me", "please", "about", "it",
    "என்", "எனது", "உன்", "அது", "இது", "எங்கே", "என்ன", "என்று", "நினைவில்",
    "வைத்துக்கொள்", "சொல்", "இருக்கிறது", "உள்ளது", "பற்றி", "la", "enga", "enna",
    "irukku", "nu", "nyabagam", "vechiko", "en",
}


class Memory:
    """Thread-safe SQLite persistent memory plus sliding-window conversation history."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        db_rel = cfg.get("database", {}).get("path", "data/jarvis.db")
        self.db_path: Path = PROJECT_ROOT / db_rel
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        max_turns = int(cfg.get("llm", {}).get("max_history_turns", 10))
        self.short_term: deque[dict[str, str]] = deque(maxlen=max(2, max_turns * 2))
        self._lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fact TEXT NOT NULL,
                    keywords TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def add_turn(self, role: str, content: str, lang: str = "ta") -> None:
        """Append a message to short-term memory and persist to conversations table."""
        text = (content or "").strip()
        if not text:
            return
        self.short_term.append({"role": role, "content": text})
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (role, content, lang, created_at) VALUES (?, ?, ?, ?)",
                (role, text, lang, now),
            )

    def get_recent_messages(self, limit: int | None = None) -> list[dict[str, str]]:
        """Return recent short-term chat messages in chronological order."""
        items = list(self.short_term)
        if limit is not None and limit > 0:
            return items[-limit:]
        return items

    def set_preference(self, key: str, value: str) -> None:
        """Store or update a user preference (e.g. user_name, city)."""
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key.strip().lower(), value.strip(), now),
            )

    def get_preference(self, key: str, default: str = "") -> str:
        """Retrieve a stored preference."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM preferences WHERE key = ?",
                (key.strip().lower(),),
            ).fetchone()
        return str(row["value"]) if row else default

    @staticmethod
    def _extract_tokens(text: str) -> set[str]:
        tokens = set(re.findall(r"[\w\u0B80-\u0BFF]+", text.lower()))
        return {t for t in tokens if len(t) >= 2 and t not in _STOP_WORDS}

    def save_fact(self, fact: str) -> int:
        """Save a remembered fact in SQLite and return its row id."""
        cleaned = " ".join((fact or "").split())
        tokens = sorted(self._extract_tokens(cleaned))
        keywords = " ".join(tokens)
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO facts (fact, keywords, created_at) VALUES (?, ?, ?)",
                (cleaned, keywords, now),
            )
            return int(cur.lastrowid or 0)

    def search_facts(self, query: str, limit: int = 5) -> list[str]:
        """Find stored facts matching keywords in the query."""
        q_tokens = self._extract_tokens(query)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, fact, keywords FROM facts ORDER BY id DESC"
            ).fetchall()

        if not rows:
            return []

        if not q_tokens:
            return [str(r["fact"]) for r in rows[:limit]]

        scored: list[tuple[int, int, str]] = []
        for row in rows:
            fact_text = str(row["fact"])
            fact_lower = fact_text.lower()
            kw_tokens = set(str(row["keywords"]).split()) | self._extract_tokens(fact_text)

            overlap = len(q_tokens & kw_tokens)
            # Also allow partial Tamil/Tanglish stem matches
            partial = sum(
                1 for qt in q_tokens
                if len(qt) >= 3 and any(qt in ft or ft in qt for ft in kw_tokens)
            )
            substring_bonus = sum(1 for qt in q_tokens if qt in fact_lower)
            score = overlap * 3 + partial * 2 + substring_bonus
            if score > 0:
                scored.append((score, int(row["id"]), fact_text))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:limit]]

    def list_facts(self, limit: int = 20) -> list[str]:
        """Return the most recently saved facts."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT fact FROM facts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [str(r["fact"]) for r in rows]

    def forget_facts(self, query: str) -> int:
        """Delete facts matching the query tokens; returns number of deleted rows."""
        q_tokens = self._extract_tokens(query)
        if not q_tokens:
            return 0

        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT id, fact, keywords FROM facts").fetchall()
            to_delete: list[int] = []
            for row in rows:
                fact_tokens = set(str(row["keywords"]).split()) | self._extract_tokens(str(row["fact"]))
                if q_tokens & fact_tokens:
                    to_delete.append(int(row["id"]))
            if not to_delete:
                return 0
            placeholders = ",".join("?" for _ in to_delete)
            conn.execute(f"DELETE FROM facts WHERE id IN ({placeholders})", to_delete)
            return len(to_delete)

    def build_context_summary(self, query: str = "") -> str:
        """Format user name, preferences, and relevant facts for LLM system context."""
        parts: list[str] = []
        user_name = self.get_preference("user_name")
        if user_name:
            parts.append(f"User's name: {user_name}")

        relevant = self.search_facts(query, limit=4) if query else self.list_facts(limit=4)
        if not relevant and query:
            relevant = self.list_facts(limit=3)
        if relevant:
            facts_str = "; ".join(relevant)
            parts.append(f"Remembered user facts: {facts_str}")

        return "\n".join(parts)
