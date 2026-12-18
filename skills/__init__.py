"""Auto-discovery plugin loader for JARVIS skills."""

from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
import logging
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("jarvis.skills")


@dataclass
class SkillSpec:
    """Contract returned by every skill module's register() function."""

    name: str
    description: str
    keywords: dict[str, list[str]]
    handler: Callable[[str, dict[str, Any]], str]
    parameters: dict[str, Any] = field(default_factory=dict)
    requires_confirmation: bool = False
    priority: int = 0


def load_skills(skills_dir: Path | None = None) -> list[SkillSpec]:
    """Import every *.py file in skills/ and collect SkillSpec objects from register()."""
    base_dir = skills_dir or Path(__file__).resolve().parent
    loaded: list[SkillSpec] = []

    for py_file in sorted(base_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue

        module_name = f"skills.{py_file.stem}"
        try:
            import sys

            if module_name in sys.modules:
                module = sys.modules[module_name]
            else:
                spec = importlib.util.spec_from_file_location(module_name, py_file)
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)

            register_fn = getattr(module, "register", None)
            if not callable(register_fn):
                logger.warning("Skill %s skipped: missing register()", py_file.name)
                continue

            result = register_fn()
            if isinstance(result, SkillSpec):
                loaded.append(result)
            elif isinstance(result, (list, tuple)):
                for item in result:
                    if isinstance(item, SkillSpec):
                        loaded.append(item)
            logger.info("Loaded skill plugin: %s", py_file.name)
        except Exception as exc:
            logger.exception("Failed loading skill %s: %s", py_file.name, exc)

    return loaded
