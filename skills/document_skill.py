"""Document & PDF Assistant (local RAG): summarize and answer questions on PDF/DOCX/TXT files."""

from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import Any

from core.config import NOTES_DIR
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.document")

_DOC_EXTS = {".pdf", ".docx", ".txt", ".md", ".csv"}


def _search_roots() -> list[Path]:
    return [
        Path.home() / "Desktop",
        Path.home() / "OneDrive" / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
        NOTES_DIR,
    ]


def find_document(hint: str) -> Path | None:
    """Resolve an explicit path or search common folders for a matching document."""
    raw = hint.strip(" \"'")
    p = Path(raw)
    if raw and p.exists() and p.is_file() and p.suffix.lower() in _DOC_EXTS:
        return p

    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9_.\-\u0B80-\u0BFF]+", raw) if len(t) >= 2]
    if not tokens:
        return None

    best_path: Path | None = None
    best_score = 0
    for root in _search_roots():
        if not root.exists():
            continue
        for item in root.iterdir():
            if not item.is_file() or item.suffix.lower() not in _DOC_EXTS:
                continue
            name_l = item.name.lower()
            score = sum(1 for t in tokens if t in name_l)
            if score > best_score:
                best_score = score
                best_path = item
    return best_path


def extract_document_text(path: Path, max_chars: int = 20000) -> str:
    """Extract UTF-8 text from PDF, DOCX, or plain-text/markdown/CSV files."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        chunks = [page.extract_text() or "" for page in reader.pages[:30]]
        return "\n".join(chunks).strip()[:max_chars]

    if ext == ".docx":
        from docx import Document

        doc = Document(str(path))
        chunks = [para.text for para in doc.paragraphs if para.text.strip()]
        return "\n".join(chunks).strip()[:max_chars]

    return path.read_text(encoding="utf-8", errors="replace").strip()[:max_chars]


def _select_relevant_chunks(text: str, question: str, chunk_size: int = 900, top_k: int = 3) -> str:
    chunks = [text[i : i + chunk_size] for i in range(0, len(text), chunk_size) if text[i : i + chunk_size].strip()]
    if len(chunks) <= top_k:
        return "\n\n".join(chunks)

    q_words = set(re.findall(r"[\w\u0B80-\u0BFF]+", question.lower()))
    scored = []
    for idx, ch in enumerate(chunks):
        c_words = set(re.findall(r"[\w\u0B80-\u0BFF]+", ch.lower()))
        scored.append((len(q_words & c_words), -idx, ch))
    scored.sort(reverse=True)
    return "\n\n".join(item[2] for item in scored[:top_k])


def handle(query: str, context: dict[str, Any]) -> str:
    """Summarize or answer questions about a PDF, DOCX, or text document."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")

    try:
        cleaned = re.sub(
            r"(summarize pdf|summarize document|read pdf|ask pdf|about|இந்த pdf-ஐ சுருக்கு|pdf சுருக்கு|ஆவணம் படி|சுருக்கு)",
            " ",
            query,
            flags=re.IGNORECASE,
        )
        path = find_document(cleaned)
        if path is None:
            return get_response(responses, "document.not_found", lang)

        text = extract_document_text(path)
        if not text:
            return get_response(responses, "document.empty", lang, name=path.name)

        is_question = any(w in query.lower() for w in ("?", "what", "who", "how", "why", "ask", "பற்றி", "என்ன", "எப்படி"))
        excerpt = _select_relevant_chunks(text, query) if is_question else text[:3500]

        if brain is not None:
            if is_question:
                prompt = (
                    f"Based ONLY on this document ({path.name}), answer '{query}' in 2-3 short spoken "
                    f"{'Tamil' if lang == 'ta' else 'English'} sentences:\n\n{excerpt}"
                )
            else:
                prompt = (
                    f"Summarize this document ({path.name}) in 2-3 short spoken "
                    f"{'Tamil' if lang == 'ta' else 'English'} sentences:\n\n{excerpt}"
                )
            reply, _ = brain.respond(prompt, lang=lang)
            if reply and "ollama" not in reply.lower() and "ஓலாமா" not in reply:
                return reply

        preview = excerpt[:260].replace("\n", " ").strip() + ("..." if len(excerpt) > 260 else "")
        return get_response(responses, "document.summary", lang, name=path.name, summary=preview)
    except Exception as exc:
        logger.exception("Document skill failed: %s", exc)
        return get_response(responses, "document.error", lang)


def register() -> SkillSpec:
    """Register the PDF & Document Assistant plugin."""
    return SkillSpec(
        name="document",
        description="Read, summarize, or answer questions about PDF, DOCX, and text files.",
        keywords={
            "ta": ["இந்த pdf", "pdf சுருக்கு", "ஆவணம் சுருக்கு", "ஆவணம் படி", "டாகுமெண்ட் படி"],
            "tanglish": ["pdf summarize pannu", "document summarize pannu", "pdf padi"],
            "en": ["summarize pdf", "read pdf", "ask pdf", "summarize document", "read document", "analyze pdf"],
        },
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Document file name/path and optional question."},
            },
        },
        handler=handle,
        priority=3,
    )
