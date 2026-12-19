"""Programming & Developer Assistant skill (100% free: Ollama + local git/Python tools)."""

from __future__ import annotations

import logging
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import pyperclip

from core.config import PROJECT_ROOT
from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.coding_assistant")

_COMMON_REGEX: dict[str, str] = {
    "email": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
    "phone": r"^\+?\d[\d\s-]{8,14}\d$",
    "url": r"https?://[^\s/$.?#].[^\s]*",
    "date": r"^\d{4}-\d{2}-\d{2}$",
    "ipv4": r"^(?:\d{1,3}\.){3}\d{1,3}$",
    "pincode": r"^[1-9]\d{5}$",
}


def _copy_safe(text: str) -> None:
    try:
        pyperclip.copy(text)
    except Exception:
        pass


def _paste_safe() -> str:
    try:
        return (pyperclip.paste() or "").strip()
    except Exception:
        return ""


def _scaffold_python_project(name: str, base_dir: Path | None = None) -> Path:
    safe = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .") or "my_python_app"
    root = (base_dir or (Path.home() / "Desktop")) / safe
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "__init__.py").write_text("", encoding="utf-8")
    (root / "src" / "main.py").write_text(
        'def main() -> None:\n    print("Hello from ' + safe + '!")\n\nif __name__ == "__main__":\n    main()\n',
        encoding="utf-8",
    )
    (root / "tests" / "test_main.py").write_text(
        "def test_placeholder() -> None:\n    assert True\n",
        encoding="utf-8",
    )
    (root / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (root / ".gitignore").write_text(".venv/\n__pycache__/\n*.pyc\n.env\n", encoding="utf-8")
    (root / "README.md").write_text(f"# {safe}\n\nCreated by JARVIS.\n", encoding="utf-8")
    try:
        subprocess.run(["git", "init"], cwd=str(root), capture_output=True, timeout=5, check=False)
    except Exception:
        pass
    return root


def _extract_code_block(text: str) -> str:
    m = re.search(r"```(?:\w+)?\n(.*?)```", text, flags=re.DOTALL)
    return m.group(1).strip() if m else text.strip()


def handle(query: str, context: dict[str, Any]) -> str:
    """Handle coding, debugging, conversion, git, testing, scaffolding, and regex/SQL tasks."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    brain = context.get("brain")
    set_pending = context.get("set_pending_action")
    lowered = query.lower()

    try:
        # 1. Quick Python project scaffolder
        if any(w in lowered for w in ("create python project", "scaffold project", "new python project", "பைதான் ப்ராஜெக்ட் உருவாக்கு")):
            name = re.sub(
                r"(create python project|scaffold project|new python project|பைதான் ப்ராஜெக்ட் உருவாக்கு|named|called)",
                " ",
                query,
                flags=re.IGNORECASE,
            )
            name = " ".join(name.split()).strip(" :,-")
            if not name:
                return get_response(responses, "coding.missing_project_name", lang)
            proj_path = _scaffold_python_project(name)
            return get_response(responses, "coding.project_created", lang, name=proj_path.name, path=str(proj_path))

        # 2. Git helper
        if any(w in lowered for w in ("git status", "கிட் ஸ்டேட்டஸ்")):
            proc = subprocess.run(
                ["git", "status", "-s"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            out = (proc.stdout or proc.stderr or "").strip()
            if not out:
                return get_response(responses, "coding.git_clean", lang)
            summary = "; ".join(line.strip() for line in out.splitlines()[:6])
            return get_response(responses, "coding.git_status", lang, status=summary)

        if any(w in lowered for w in ("git diff", "கிட் மாற்றங்கள்")):
            proc = subprocess.run(
                ["git", "diff", "--stat"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            out = (proc.stdout or "").strip()
            if not out:
                return get_response(responses, "coding.git_clean", lang)
            return get_response(responses, "coding.git_diff", lang, diff=out[:220])

        if any(w in lowered for w in ("commit message", "கமிட் மெசேஜ்")):
            proc = subprocess.run(
                ["git", "diff", "--stat"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            diff_stat = (proc.stdout or "").strip()
            if not diff_stat:
                return get_response(responses, "coding.git_clean", lang)
            if brain is not None:
                msg, _ = brain.respond(
                    f"Suggest a single concise conventional commit message for these changes:\n{diff_stat}",
                    lang="en",
                )
                _copy_safe(msg)
                return get_response(responses, "coding.commit_suggested", lang, message=msg)
            return get_response(responses, "coding.ollama_needed", lang)

        # 3. Run pytest / scripts (confirm script execution)
        if any(w in lowered for w in ("run pytest", "run tests", "டெஸ்ட் இயக்கு")):
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            tail = (proc.stdout or proc.stderr or "").strip().splitlines()
            summary = tail[-1] if tail else f"exit code {proc.returncode}"
            return get_response(responses, "coding.test_result", lang, summary=summary)

        if any(w in lowered for w in ("run script", "ஸ்கிரிப்ட் இயக்கு")):
            script = re.sub(
                r"(run script|ஸ்கிரிப்ட் இயக்கு)",
                " ",
                query,
                flags=re.IGNORECASE,
            ).strip(" :,-'\"")
            if not script:
                return get_response(responses, "coding.missing_script", lang)

            def _do_run_script(confirm_lang: str) -> str:
                proc = subprocess.run(
                    [sys.executable, script],
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                out = (proc.stdout or proc.stderr or "").strip()
                preview = out[:200] + ("..." if len(out) > 200 else "")
                return get_response(responses, "coding.script_done", confirm_lang, output=preview or "Done")

            if callable(set_pending):
                set_pending(_do_run_script)
            return get_response(responses, "coding.confirm_script", lang, script=script)

        # 4. Regex & SQL generator
        if "regex" in lowered or "ரெஜெக்ஸ்" in lowered:
            for key, pattern in _COMMON_REGEX.items():
                if key in lowered:
                    _copy_safe(pattern)
                    print(f"[REGEX] {pattern}")
                    return get_response(responses, "coding.regex_ready", lang, pattern=pattern)
            if brain is not None:
                reply, _ = brain.respond(
                    f"Return ONLY a concise regex pattern and 1 short line explaining it for: {query}",
                    lang="en",
                )
                _copy_safe(reply)
                return get_response(responses, "coding.regex_ready", lang, pattern=reply[:180])
            return get_response(responses, "coding.ollama_needed", lang)

        if any(w in lowered for w in ("sql query", "sql for", "எஸ்கியூஎல்")):
            if brain is not None:
                reply, _ = brain.respond(
                    f"Write a clean SQL query for: {query}. Output SQL in a code block.",
                    lang="en",
                )
                _copy_safe(_extract_code_block(reply))
                print(f"[SQL]\n{reply}")
                return get_response(responses, "coding.code_copied", lang)
            return get_response(responses, "coding.ollama_needed", lang)

        # 5. Debug / Fix code from clipboard
        if any(w in lowered for w in ("debug code", "fix code", "fix error", "கோட் சரிசெய்", "பிழை சரிசெய்")):
            clip = _paste_safe()
            if not clip:
                return get_response(responses, "clipboard.empty", lang)
            if brain is None:
                return get_response(responses, "coding.ollama_needed", lang)
            prompt = (
                f"Find the bug in this code/error, provide the fixed code inside a markdown code block, "
                f"and explain the fix in 1-2 short {'Tamil' if lang == 'ta' else 'English'} sentences:\n\n{clip[:3500]}"
            )
            reply, _ = brain.respond(prompt, lang=lang)
            fixed = _extract_code_block(reply)
            _copy_safe(fixed)
            print(f"[DEBUG FIX]\n{reply}")
            return get_response(responses, "coding.debug_done", lang, summary=reply[:220])

        # 6. Convert clipboard code to another language
        if any(w in lowered for w in ("convert code", "ஆக மாற்று")):
            clip = _paste_safe()
            if not clip:
                return get_response(responses, "clipboard.empty", lang)
            if brain is None:
                return get_response(responses, "coding.ollama_needed", lang)
            reply, _ = brain.respond(
                f"Convert this code according to the request '{query}'. Return code inside a markdown code block.\n\n{clip[:3500]}",
                lang="en",
            )
            _copy_safe(_extract_code_block(reply))
            print(f"[CONVERTED CODE]\n{reply}")
            return get_response(responses, "coding.code_copied", lang)

        # 7. Generate code / boilerplate
        if brain is None:
            return get_response(responses, "coding.ollama_needed", lang)
        reply, _ = brain.respond(
            f"Write clean, concise code for: {query}. Put the code in a markdown code block.",
            lang="en",
        )
        _copy_safe(_extract_code_block(reply))
        print(f"[GENERATED CODE]\n{reply}")
        return get_response(responses, "coding.code_copied", lang)
    except Exception as exc:
        logger.exception("Coding assistant skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register the Programming & Developer Assistant plugin."""
    return SkillSpec(
        name="coding_assistant",
        description="Debug/fix/convert/generate code, git status/diff/commit suggestions, run pytest/scripts, scaffold Python projects, and build regex/SQL.",
        keywords={
            "ta": [
                "கோட் சரிசெய்", "பிழை சரிசெய்", "code எழுது", "பைதான் ப்ராஜெக்ட் உருவாக்கு",
                "கிட் ஸ்டேட்டஸ்", "கிட் மாற்றங்கள்", "கமிட் மெசேஜ்",
                "டெஸ்ட் இயக்கு", "ஸ்கிரிப்ட் இயக்கு", "ரெஜெக்ஸ்", "எஸ்கியூஎல்",
            ],
            "tanglish": [
                "code ezhuthu", "debug pannu", "fix pannu code", "git status",
                "python project create pannu", "regex kudu", "sql query kudu",
            ],
            "en": [
                "debug code", "fix code", "fix error", "generate code", "write code for",
                "convert code to", "git status", "git diff", "commit message",
                "run pytest", "run tests", "run script",
                "create python project", "scaffold project", "regex for", "sql query for", "sql for",
            ],
        },
        requires_confirmation=False,
        handler=handle,
        priority=3,
    )
