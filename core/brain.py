"""Local Ollama LLM brain with tool-calling, memory context, and optional Gemini fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from core.lang_utils import get_response
from core.memory import Memory
from skills import SkillSpec

logger = logging.getLogger("jarvis.brain")

DEFAULT_SYSTEM_PROMPT = (
    "You are JARVIS. ALWAYS reply in natural spoken Tamil (Tamil script) "
    "unless the user speaks English. Keep answers to 1-3 short sentences, "
    "polite and witty, call the user 'சார்'."
)


class Brain:
    """Conversational AI & tool-calling engine backed by Ollama (free/local) + optional Gemini."""

    def __init__(
        self,
        cfg: dict[str, Any],
        responses: dict[str, Any],
        memory: Memory,
    ) -> None:
        self.cfg = cfg
        self.responses = responses
        self.memory = memory

        llm_cfg = cfg.get("llm", {})
        self.ollama_url: str = str(llm_cfg.get("ollama_url", "http://localhost:11434")).rstrip("/")
        self.model: str = str(llm_cfg.get("model", "gemma3"))
        self.temperature: float = float(llm_cfg.get("temperature", 0.6))
        self.system_prompt: str = str(llm_cfg.get("system_prompt", DEFAULT_SYSTEM_PROMPT)).strip()

        api_keys = cfg.get("api_keys", {})
        self.gemini_api_key: str = str(api_keys.get("gemini_api_key", "") or "").strip()

    def _build_system_message(self, query: str, lang: str) -> str:
        sections = [self.system_prompt]
        if lang == "en":
            sections.append("The user spoke in English. Reply concisely in natural English.")
        else:
            sections.append(
                "Reply strictly in natural spoken Tamil script (தமிழ்). "
                "Do not write Tamil words in English letters."
            )

        mem_ctx = self.memory.build_context_summary(query)
        if mem_ctx:
            sections.append(f"Context from memory:\n{mem_ctx}")

        return "\n\n".join(sections)

    @staticmethod
    def _skills_to_ollama_tools(skills: list[SkillSpec] | None) -> list[dict[str, Any]]:
        if not skills:
            return []
        tools: list[dict[str, Any]] = []
        for skill in skills:
            params = skill.parameters or {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "User request text for this tool.",
                    }
                },
            }
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": skill.name,
                        "description": skill.description,
                        "parameters": params,
                    },
                }
            )
        return tools

    def _execute_tool_call(
        self,
        tool_call: dict[str, Any],
        skills_map: dict[str, SkillSpec],
        original_query: str,
        lang: str,
    ) -> str | None:
        fn = tool_call.get("function", {})
        name = str(fn.get("name", "")).strip()
        skill = skills_map.get(name)
        if skill is None:
            return None

        raw_args = fn.get("arguments", {})
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError:
                args = {}
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            args = {}

        # Reconstruct query from extracted arguments or fall back to original utterance
        extracted_parts = [str(v).strip() for v in args.values() if str(v).strip()]
        tool_query = " ".join(extracted_parts) if extracted_parts else original_query

        context = {
            "cfg": self.cfg,
            "responses": self.responses,
            "memory": self.memory,
            "lang": lang,
            "tool_args": args,
            "via_llm_tool": True,
        }
        try:
            logger.info("Executing LLM tool call '%s' with args=%s", name, args)
            return skill.handler(tool_query, context)
        except Exception as exc:
            logger.exception("Tool '%s' failed during LLM call: %s", name, exc)
            return get_response(self.responses, "system.error_generic", lang)

    def _call_ollama(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        if tools:
            payload["tools"] = tools

        resp = requests.post(
            f"{self.ollama_url}/api/chat",
            json=payload,
            timeout=45,
        )
        if resp.status_code == 400 and tools:
            # Model may not support native Ollama tool calling; retry as plain chat
            logger.debug("Model %s rejected tools param; retrying without tools.", self.model)
            payload.pop("tools", None)
            resp = requests.post(
                f"{self.ollama_url}/api/chat",
                json=payload,
                timeout=45,
            )
        resp.raise_for_status()
        return resp.json()

    def _call_gemini(self, query: str, system_msg: str) -> str:
        """Optional free-tier Gemini API fallback when Ollama is offline."""
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
        contents: list[dict[str, Any]] = []
        for turn in self.memory.get_recent_messages(limit=8):
            role = "model" if turn["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": turn["content"]}]})
        contents.append({"role": "user", "parts": [{"text": query}]})

        payload = {
            "system_instruction": {"parts": [{"text": system_msg}]},
            "contents": contents,
            "generationConfig": {"temperature": self.temperature, "maxOutputTokens": 256},
        }
        resp = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.gemini_api_key,
            },
            json=payload,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini returned empty candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        return " ".join(p.get("text", "") for p in parts).strip()

    def respond(
        self,
        query: str,
        lang: str = "ta",
        skills: list[SkillSpec] | None = None,
    ) -> tuple[str, str | None]:
        """Generate a reply (and optional invoked skill name) using Ollama or Gemini fallback."""
        system_msg = self._build_system_message(query, lang)
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_msg}]
        messages.extend(self.memory.get_recent_messages())
        messages.append({"role": "user", "content": query})

        skills_map = {s.name: s for s in (skills or [])}
        tools = self._skills_to_ollama_tools(skills)

        reply = ""
        used_skill: str | None = None

        try:
            data = self._call_ollama(messages, tools=tools or None)
            msg = data.get("message", {})
            tool_calls = msg.get("tool_calls") or []
            if tool_calls:
                first_call = tool_calls[0]
                tool_name = first_call.get("function", {}).get("name")
                tool_output = self._execute_tool_call(first_call, skills_map, query, lang)
                if tool_output:
                    reply = tool_output
                    used_skill = tool_name
            if not reply:
                reply = str(msg.get("content", "")).strip()
        except Exception as ollama_exc:
            logger.warning("Ollama unavailable (%s)", ollama_exc)
            if self.gemini_api_key:
                try:
                    reply = self._call_gemini(query, system_msg)
                    used_skill = "gemini"
                except Exception as gemini_exc:
                    logger.warning("Gemini fallback failed: %s", gemini_exc)
                    reply = ""

        if not reply:
            reply = get_response(self.responses, "brain.ollama_unavailable", lang, model=self.model)
            return reply, used_skill

        self.memory.add_turn("user", query, lang=lang)
        self.memory.add_turn("assistant", reply, lang=lang)
        return reply, used_skill
