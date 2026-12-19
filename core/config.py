"""Configuration, UTF-8 console enforcement, and logging for JARVIS."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
from typing import Any

from dotenv import load_dotenv
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
NOTES_DIR = DATA_DIR / "notes"
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_RESPONSES_PATH = PROJECT_ROOT / "tamil_responses.yaml"


def ensure_utf8_environment() -> None:
    """Force UTF-8 encoding on Windows consoles and Python standard streams."""
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
        except Exception:
            pass

    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a UTF-8 YAML file safely."""
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        return {}
    return data


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load config.yaml and merge optional .env / environment overrides."""
    ensure_utf8_environment()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    NOTES_DIR.mkdir(parents=True, exist_ok=True)

    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, encoding="utf-8")
    else:
        load_dotenv()

    cfg = load_yaml(config_path or DEFAULT_CONFIG_PATH)

    api_keys = cfg.setdefault("api_keys", {})
    env_map = {
        "gemini_api_key": "GEMINI_API_KEY",
        "gmail_address": "JARVIS_GMAIL_ADDRESS",
        "gmail_app_password": "JARVIS_GMAIL_APP_PASSWORD",
        "telegram_bot_token": "TELEGRAM_BOT_TOKEN",
        "telegram_allowed_user_id": "TELEGRAM_ALLOWED_USER_ID",
    }
    for cfg_key, env_key in env_map.items():
        env_val = os.getenv(env_key, "").strip()
        if env_val:
            api_keys[cfg_key] = env_val

    return cfg


def load_responses(responses_path: Path | None = None) -> dict[str, Any]:
    """Load tamil_responses.yaml template dictionary."""
    return load_yaml(responses_path or DEFAULT_RESPONSES_PATH)


def setup_logging(cfg: dict[str, Any] | None = None) -> logging.Logger:
    """Configure rotating UTF-8 file logging and console logging."""
    log_cfg = (cfg or {}).get("logging", {})
    rel_file = log_cfg.get("file", "data/jarvis.log")
    log_file = PROJECT_ROOT / rel_file
    log_file.parent.mkdir(parents=True, exist_ok=True)

    level_name = str(log_cfg.get("level", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    max_bytes = int(log_cfg.get("max_bytes", 2_097_152))
    backup_count = int(log_cfg.get("backup_count", 3))

    root_logger = logging.getLogger("jarvis")
    if root_logger.handlers:
        root_logger.setLevel(level)
        return root_logger

    root_logger.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.WARNING)
    root_logger.addHandler(console_handler)

    return root_logger
