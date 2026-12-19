"""Local Duplicate File Finder & Confirmed Cleanup skill (size + SHA-256 hash)."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import logging
import os
from pathlib import Path
from typing import Any

from core.lang_utils import float_to_tamil, get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.duplicate_finder")

_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "AppData"}


def _sha256_file(path: Path, chunk_size: int = 65536) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def find_duplicates(roots: list[Path], max_files: int = 2000) -> list[tuple[Path, Path, int]]:
    """Return list of (duplicate_copy, original_keep, size_bytes) across roots."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    seen = 0
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fn in filenames:
                p = Path(dirpath) / fn
                try:
                    sz = p.stat().st_size
                except OSError:
                    continue
                if sz == 0:
                    continue
                by_size[sz].append(p)
                seen += 1
                if seen >= max_files:
                    break
            if seen >= max_files:
                break

    dups: list[tuple[Path, Path, int]] = []
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, Path] = {}
        for p in paths:
            try:
                digest = _sha256_file(p)
            except OSError:
                continue
            if digest in by_hash:
                dups.append((p, by_hash[digest], sz))
            else:
                by_hash[digest] = p
    return dups


def _target_roots(query: str) -> list[Path]:
    low = query.lower()
    if "downloads" in low or "டவுன்லோட்ஸ்" in low:
        return [Path.home() / "Downloads"]
    if "documents" in low or "ஆவணங்கள்" in low:
        return [Path.home() / "Documents"]
    if "desktop" in low or "டெஸ்க்டாப்" in low:
        return [Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop"]
    return [Path.home() / "Downloads", Path.home() / "Documents"]


def handle(query: str, context: dict[str, Any]) -> str:
    """Find duplicate files by SHA-256 and optionally remove them after confirmation."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        roots = _target_roots(query)
        dups = find_duplicates(roots)
        if not dups:
            return get_response(responses, "duplicates.none", lang)

        total_mb = round(sum(sz for _, _, sz in dups) / (1024 * 1024), 2)
        mb_str = str(total_mb)
        count = len(dups)

        wants_clean = any(w in lowered for w in ("clean", "delete", "remove", "அழி", "நீக்கு", "சுத்தம்"))
        if wants_clean and callable(set_pending):
            def _do_delete(confirm_lang: str) -> str:
                removed = 0
                for dup_path, _, _ in dups:
                    try:
                        if dup_path.exists():
                            dup_path.unlink()
                            removed += 1
                    except OSError:
                        pass
                return get_response(
                    responses,
                    "duplicates.deleted",
                    confirm_lang,
                    count=number_to_tamil(removed) if confirm_lang == "ta" else str(removed),
                    mb=float_to_tamil(mb_str) if confirm_lang == "ta" else mb_str,
                )

            set_pending(_do_delete)
            return get_response(
                responses,
                "duplicates.confirm_delete",
                lang,
                count=number_to_tamil(count) if lang == "ta" else str(count),
                mb=float_to_tamil(mb_str) if lang == "ta" else mb_str,
            )

        sample = ", ".join(p.name for p, _, _ in dups[:3])
        return get_response(
            responses,
            "duplicates.found",
            lang,
            count=number_to_tamil(count) if lang == "ta" else str(count),
            mb=float_to_tamil(mb_str) if lang == "ta" else mb_str,
            sample=sample,
        )
    except Exception as exc:
        logger.exception("Duplicate finder failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register local duplicate file finder and cleanup plugin."""
    return SkillSpec(
        name="duplicate_finder",
        description="Find duplicate files using SHA-256 hashes and delete duplicates after confirmation.",
        keywords={
            "ta": ["duplicate files கண்டுபிடி", "நகல் கோப்புகள்", "நகல் கோப்புகளை அழி"],
            "tanglish": ["duplicate files kandupidi", "duplicate files clean pannu"],
            "en": [
                "find duplicate files", "find duplicates", "duplicate files",
                "clean duplicate files", "delete duplicates", "remove duplicate files",
            ],
        },
        requires_confirmation=True,
        handler=handle,
        priority=3,
    )
