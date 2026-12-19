"""Rule-based multilingual intent router (Tamil, English, Tanglish) + Phase 2 LLM hook."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
from typing import Any, Callable

from core.lang_utils import (
    contains_tamil,
    detect_language,
    get_response,
    normalize_tanglish,
    reply_language_for,
)
from skills import SkillSpec

logger = logging.getLogger("jarvis.router")

SWITCH_TO_ENGLISH = {
    "speak in english", "switch to english", "english please",
    "talk in english", "reply in english",
}
SWITCH_TO_TAMIL = {
    "தமிழில் பேசு", "தமிழ் பேசு", "தமிழில் சொல்",
    "speak in tamil", "switch to tamil", "tamil please",
    "tamil la pesu", "tamizh pesu", "tamil pesu",
}
STOP_WORDS = {"நிறுத்து", "போதும்", "stop", "quiet", "cancel speech"}
CONFIRM_YES = {
    "ஆம்", "ஆமா", "சரி", "அனுப்பு", "செய்", "உறுதி",
    "yes", "yeah", "yep", "confirm", "ok", "okay", "send", "proceed", "do it",
    "aam", "aama", "sari", "seri", "anuppu",
}
CONFIRM_NO = {
    "வேண்டாம்", "இல்லை", "ரத்து", "நிறுத்து", "வேணாம்",
    "no", "nope", "cancel", "abort", "stop", "dont", "don't",
    "vendaam", "vena", "illa", "illai",
}
EXIT_WORDS = {
    "வெளியேறு", "விடைபெறுகிறேன்", "போதும் கிளம்பு",
    "exit", "quit", "goodbye", "bye jarvis", "shutdown jarvis",
}


@dataclass
class RouteResult:
    """Result returned by Router.route()."""

    reply: str
    reply_lang: str
    skill_name: str | None = None
    should_exit: bool = False
    control_action: str | None = None


class Router:
    """Routes user utterances via multilingual rules first, then optional LLM brain."""

    def __init__(
        self,
        skills: list[SkillSpec],
        cfg: dict[str, Any],
        responses: dict[str, Any],
        brain: Any = None,
        memory: Any = None,
        speaker: Any = None,
        listener: Any = None,
        monitor: Any = None,
    ) -> None:
        self.skills = skills
        self.cfg = cfg
        self.responses = responses
        self.brain = brain
        self.memory = memory
        self.speaker = speaker
        self.listener = listener
        self.monitor = monitor
        self.active_lang: str = cfg.get("language", {}).get("default", "ta")
        self.auto_detect: bool = bool(cfg.get("language", {}).get("auto_detect", True))
        self._pending_action: Callable[[str], str] | None = None
        self._pending_skill: str | None = None

    def _matches_keyword(self, text_lower: str, keyword: str) -> bool:
        kw = keyword.strip().lower()
        if not kw:
            return False
        if contains_tamil(kw):
            return kw in text_lower
        # Use word boundaries for Latin keywords so short tokens don't false-match
        pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
        return bool(re.search(pattern, text_lower))

    def match_skill(self, text: str) -> tuple[SkillSpec | None, str]:
        """Find the highest-scoring skill matching Tamil, English, or Tanglish keywords."""
        text_lower = (text or "").strip().lower()
        if not text_lower:
            return None, ""
        text_norm = normalize_tanglish(text_lower)

        best_skill: SkillSpec | None = None
        best_kw = ""
        best_score = (-1, -1)

        for skill in self.skills:
            for group in ("ta", "tanglish", "en"):
                for kw in skill.keywords.get(group, []):
                    if self._matches_keyword(text_lower, kw) or (
                        text_norm != text_lower and self._matches_keyword(text_norm, kw)
                    ):
                        score = (skill.priority, len(kw))
                        if score > best_score:
                            best_score = score
                            best_skill = skill
                            best_kw = kw

        return best_skill, best_kw

    def route(self, text: str) -> RouteResult:
        """Process a user query and return the spoken response and metadata."""
        cleaned = (text or "").strip()
        if not cleaned:
            return RouteResult(
                reply=get_response(self.responses, "system.not_understood", self.active_lang),
                reply_lang=self.active_lang,
            )

        lowered = cleaned.lower()
        detected = detect_language(cleaned, default=self.active_lang)
        reply_lang = (
            reply_language_for(detected, self.active_lang)
            if self.auto_detect
            else self.active_lang
        )

        # 0. Handle pending confirmation for destructive/sending actions
        if self._pending_action is not None:
            action_cb = self._pending_action
            pending_skill = self._pending_skill
            if any(self._matches_keyword(lowered, w) for w in CONFIRM_YES):
                self._pending_action = None
                self._pending_skill = None
                try:
                    reply = action_cb(reply_lang)
                except Exception as exc:
                    logger.exception("Confirmed action '%s' failed: %s", pending_skill, exc)
                    reply = get_response(self.responses, "system.error_generic", reply_lang)
                return RouteResult(reply=reply, reply_lang=reply_lang, skill_name=pending_skill)
            if any(self._matches_keyword(lowered, w) for w in CONFIRM_NO):
                self._pending_action = None
                self._pending_skill = None
                return RouteResult(
                    reply=get_response(self.responses, "system.cancelled", reply_lang),
                    reply_lang=reply_lang,
                    skill_name=pending_skill,
                    control_action="cancelled",
                )
            # Any unrelated query clears stale pending confirmation and proceeds
            self._pending_action = None
            self._pending_skill = None

        # 1. Built-in control commands
        if any(phrase in lowered for phrase in SWITCH_TO_ENGLISH):
            self.active_lang = "en"
            return RouteResult(
                reply=get_response(self.responses, "system.switched_to_english", "en"),
                reply_lang="en",
                control_action="lang_en",
            )

        if any(phrase in lowered for phrase in SWITCH_TO_TAMIL):
            self.active_lang = "ta"
            return RouteResult(
                reply=get_response(self.responses, "system.switched_to_tamil", "ta"),
                reply_lang="ta",
                control_action="lang_ta",
            )

        if lowered in EXIT_WORDS or any(self._matches_keyword(lowered, w) for w in EXIT_WORDS):
            return RouteResult(
                reply=get_response(self.responses, "system.goodbye", reply_lang),
                reply_lang=reply_lang,
                should_exit=True,
                control_action="exit",
            )

        if lowered in STOP_WORDS:
            return RouteResult(
                reply=get_response(self.responses, "system.stopped", reply_lang),
                reply_lang=reply_lang,
                control_action="stop",
            )

        def _set_pending(cb: Callable[[str], str], skill_name: str | None = None) -> None:
            self._pending_action = cb
            self._pending_skill = skill_name

        # 2. Rule-based multilingual skill matching
        skill, matched_kw = self.match_skill(cleaned)
        if skill is not None:
            logger.info("Matched skill '%s' via keyword '%s' (lang=%s)", skill.name, matched_kw, reply_lang)

            context = {
                "cfg": self.cfg,
                "responses": self.responses,
                "memory": self.memory,
                "brain": self.brain,
                "speaker": self.speaker,
                "listener": self.listener,
                "monitor": self.monitor,
                "router": self,
                "skills": self.skills,
                "set_pending_action": lambda cb, skill_name=skill.name: _set_pending(cb, skill_name),
                "lang": reply_lang,
                "detected_lang": detected,
                "matched_keyword": matched_kw,
            }
            try:
                reply = skill.handler(cleaned, context)
            except Exception as exc:
                logger.exception("Skill '%s' crashed: %s", skill.name, exc)
                reply = get_response(self.responses, "system.error_generic", reply_lang)
            if self.memory is not None:
                self.memory.add_turn("user", cleaned, lang=reply_lang)
                self.memory.add_turn("assistant", reply, lang=reply_lang)
            return RouteResult(reply=reply, reply_lang=reply_lang, skill_name=skill.name)

        # 3. Optional LLM Brain (multi-step tool-calling + general chat)
        if self.brain is not None:
            try:
                extra_ctx = {
                    "speaker": self.speaker,
                    "listener": self.listener,
                    "monitor": self.monitor,
                    "skills": self.skills,
                    "set_pending_action": _set_pending,
                }
                reply, used_skill = self.brain.respond(
                    cleaned,
                    lang=reply_lang,
                    skills=self.skills,
                    extra_context=extra_ctx,
                )
                return RouteResult(
                    reply=reply,
                    reply_lang=reply_lang,
                    skill_name=used_skill or "brain",
                )
            except Exception as exc:
                logger.exception("Brain error: %s", exc)

        # 4. Graceful Phase 1 fallback
        return RouteResult(
            reply=get_response(self.responses, "system.unknown_command", reply_lang),
            reply_lang=reply_lang,
        )
