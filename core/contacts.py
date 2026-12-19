"""Persistent SQLite contacts book (name -> phone number / email) for WhatsApp & Email."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from core.config import DATA_DIR


def resolve_db_path(cfg: dict[str, Any]) -> Path:
    rel = cfg.get("database", {}).get("path", "data/jarvis.db")
    p = Path(rel)
    return p if p.is_absolute() else (DATA_DIR.parent / p)


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    phone TEXT NOT NULL DEFAULT '',
                    email TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                )
                """
            )
            yield conn
    finally:
        conn.close()


def normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
    if not digits:
        return ""
    if not digits.startswith("+") and len(digits) == 10:
        return f"+91{digits}"
    return digits


def save_contact(db_path: Path, name: str, phone: str = "", email: str = "") -> dict[str, str]:
    """Insert or update a contact's phone number and/or email address."""
    clean_name = name.strip()
    clean_phone = normalize_phone(phone) if phone else ""
    clean_email = email.strip()
    now = datetime.now().isoformat(timespec="seconds")

    with _db(db_path) as conn:
        existing = conn.execute(
            "SELECT phone, email FROM contacts WHERE LOWER(name) = LOWER(?)",
            (clean_name,),
        ).fetchone()
        if existing:
            final_phone = clean_phone or str(existing["phone"])
            final_email = clean_email or str(existing["email"])
            conn.execute(
                "UPDATE contacts SET phone = ?, email = ?, updated_at = ? WHERE LOWER(name) = LOWER(?)",
                (final_phone, final_email, now, clean_name),
            )
        else:
            final_phone = clean_phone
            final_email = clean_email
            conn.execute(
                "INSERT INTO contacts (name, phone, email, updated_at) VALUES (?, ?, ?, ?)",
                (clean_name, final_phone, final_email, now),
            )
    return {"name": clean_name, "phone": final_phone, "email": final_email}


def find_contact(db_path: Path, name_or_query: str) -> dict[str, str] | None:
    """Look up a contact by exact or partial case-insensitive name match."""
    target = (name_or_query or "").strip().lower()
    if not target:
        return None
    with _db(db_path) as conn:
        row = conn.execute(
            "SELECT name, phone, email FROM contacts WHERE LOWER(name) = ?",
            (target,),
        ).fetchone()
        if row is None:
            # Check if any saved contact name appears inside the query or vice versa
            rows = conn.execute("SELECT name, phone, email FROM contacts ORDER BY LENGTH(name) DESC").fetchall()
            for r in rows:
                rname = str(r["name"]).lower()
                if rname in target or (len(target) >= 3 and target in rname):
                    row = r
                    break
    if row is None:
        return None
    return {"name": str(row["name"]), "phone": str(row["phone"]), "email": str(row["email"])}


def list_contacts(db_path: Path, limit: int = 20) -> list[dict[str, str]]:
    with _db(db_path) as conn:
        rows = conn.execute(
            "SELECT name, phone, email FROM contacts ORDER BY name ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"name": str(r["name"]), "phone": str(r["phone"]), "email": str(r["email"])} for r in rows]


def delete_contact(db_path: Path, name: str) -> bool:
    with _db(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM contacts WHERE LOWER(name) = LOWER(?)",
            (name.strip(),),
        )
        return cur.rowcount > 0
