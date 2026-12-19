"""Personal dates (birthdays/anniversaries) & scheduled daily auto-briefing skill."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from apscheduler.schedulers.background import BackgroundScheduler

from core.config import DATA_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.personal_dates")

_SCHEDULER: BackgroundScheduler | None = None


def _get_scheduler() -> BackgroundScheduler:
    global _SCHEDULER
    if _SCHEDULER is None:
        _SCHEDULER = BackgroundScheduler()
        _SCHEDULER.start()
    return _SCHEDULER


@contextmanager
def _db(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS personal_dates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    date_mmdd TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'birthday',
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


def get_todays_alerts(db_path: Path, lang: str = "ta") -> list[str]:
    """Return birthday/anniversary greeting strings matching today's MM-DD."""
    today = datetime.now().strftime("%m-%d")
    with _db(db_path) as conn:
        rows = conn.execute(
            "SELECT name, kind FROM personal_dates WHERE date_mmdd = ?",
            (today,),
        ).fetchall()
    alerts: list[str] = []
    for row in rows:
        name = str(row["name"])
        kind = str(row["kind"])
        if lang == "ta":
            label = "பிறந்தநாள்" if kind == "birthday" else "திருமண/நினைவு நாள்"
            alerts.append(f"இன்று {name} அவர்களின் {label} சார்!")
        else:
            alerts.append(f"Today is {name}'s {kind}, Sir!")
    return alerts


def handle(query: str, context: dict[str, Any]) -> str:
    """Save/list birthdays & anniversaries, or schedule a daily auto-briefing."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    speaker = context.get("speaker")
    db_path = _resolve_db_path(cfg)
    lowered = query.lower()

    try:
        # 1. Schedule daily auto-briefing (e.g. "schedule briefing at 08:00")
        if any(w in lowered for w in ("schedule briefing", "auto briefing", "தானியங்கி காலை வணக்கம்")):
            tm = re.search(r"(\d{1,2}):(\d{2})", lowered)
            if not tm:
                return get_response(responses, "personal_dates.missing_time", lang)
            hour, minute = int(tm.group(1)), int(tm.group(2))
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                return get_response(responses, "personal_dates.missing_time", lang)

            def _run_briefing() -> None:
                from skills.daily_briefing import handle as briefing_handle

                text = briefing_handle("good morning", context)
                extras = get_todays_alerts(db_path, lang=lang)
                if extras:
                    text = f"{text} {' '.join(extras)}"
                print(f"\n[AUTO-BRIEFING] {text}")
                if speaker is not None:
                    try:
                        speaker.speak(text, lang=lang)
                    except Exception:
                        pass

            scheduler = _get_scheduler()
            scheduler.add_job(
                _run_briefing,
                "cron",
                hour=hour,
                minute=minute,
                id="jarvis_daily_briefing",
                replace_existing=True,
            )
            time_s = f"{hour:02d}:{minute:02d}"
            return get_response(responses, "personal_dates.briefing_scheduled", lang, time=time_s)

        # 2. List birthdays/anniversaries
        if any(w in lowered for w in ("list birthday", "upcoming birthday", "birthdays", "list anniversaries", "பிறந்தநாள் பட்டியல்", "யார் பிறந்தநாள்")):
            with _db(db_path) as conn:
                rows = conn.execute(
                    "SELECT name, date_mmdd, kind FROM personal_dates ORDER BY date_mmdd ASC LIMIT 15"
                ).fetchall()
            if not rows:
                return get_response(responses, "personal_dates.empty", lang)
            items = [f"{r['name']} ({r['kind']}, {r['date_mmdd']})" for r in rows]
            return get_response(responses, "personal_dates.list", lang, items="; ".join(items))

        # 3. Add birthday or anniversary ("add birthday Ravi 05-14")
        date_m = re.search(r"(\d{1,2})[-/](\d{1,2})", query)
        if not date_m:
            return get_response(responses, "personal_dates.missing_date", lang)
        mm, dd = int(date_m.group(1)), int(date_m.group(2))
        if not (1 <= mm <= 12 and 1 <= dd <= 31):
            return get_response(responses, "personal_dates.missing_date", lang)
        mmdd = f"{mm:02d}-{dd:02d}"

        kind = "anniversary" if any(w in lowered for w in ("anniversary", "திருமண நாள்", "நினைவு நாள்")) else "birthday"
        name = query.replace(date_m.group(0), " ")
        for phrase in (
            "add birthday", "save birthday", "birthday", "add anniversary",
            "save anniversary", "anniversary", "பிறந்தநாள் சேர்", "பிறந்தநாள்",
            "திருமண நாள் சேர்", "நினைவு நாள் சேர்", "add pannu",
        ):
            name = re.sub(re.escape(phrase), " ", name, flags=re.IGNORECASE)
        name = " ".join(name.split()).strip(" :,-")
        if not name:
            return get_response(responses, "personal_dates.missing_name", lang)

        now = datetime.now().isoformat(timespec="seconds")
        with _db(db_path) as conn:
            conn.execute(
                "INSERT INTO personal_dates (name, date_mmdd, kind, created_at) VALUES (?, ?, ?, ?)",
                (name, mmdd, kind, now),
            )
        return get_response(responses, "personal_dates.saved", lang, name=name, date=mmdd, kind=kind)
    except Exception as exc:
        logger.exception("Personal dates skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register birthdays, anniversaries, and scheduled daily briefing plugin."""
    return SkillSpec(
        name="personal_dates",
        description="Store/list birthdays and anniversaries, and schedule daily auto-briefings.",
        keywords={
            "ta": ["பிறந்தநாள் சேர்", "பிறந்தநாள் பட்டியல்", "யார் பிறந்தநாள்", "திருமண நாள் சேர்", "தானியங்கி காலை வணக்கம்"],
            "tanglish": ["birthday add pannu", "birthdays kaattu"],
            "en": [
                "add birthday", "save birthday", "list birthdays", "upcoming birthdays",
                "add anniversary", "schedule briefing", "auto briefing",
            ],
        },
        handler=handle,
        priority=3,
    )
