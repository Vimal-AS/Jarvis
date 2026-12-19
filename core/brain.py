"""Local Ollama LLM brain with multi-step tool-calling agent loop and Gemini fallback."""

from __future__ import annotations

import json
import logging
import re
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

_TEXT_TOOL_RE = re.compile(r"TOOL_CALL:\s*(\{.*?\})", re.DOTALL)


class Brain:
    """Multi-step personal agent & conversational engine backed by Ollama + optional Gemini."""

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
        self._tools_supported: bool = True

    def _build_system_message(
        self,
        query: str,
        lang: str,
        skills: list[SkillSpec] | None = None,
        include_text_tools: bool = False,
    ) -> str:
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

        if include_text_tools and skills:
            catalog = "\n".join(f"- {s.name}: {s.description}" for s in skills)
            sections.append(
                "You can execute personal actions using tools. If the user asks you to perform "
                "an action, respond ONLY with one line:\n"
                'TOOL_CALL: {"name": "<tool_name>", "query": "<command or arguments>"}\n'
                f"Available tools:\n{catalog}"
            )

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
        name: str,
        args: dict[str, Any],
        skills_map: dict[str, SkillSpec],
        original_query: str,
        lang: str,
        extra_context: dict[str, Any] | None = None,
    ) -> tuple[str | None, bool]:
        """Run a skill tool call and return (output, pending_confirmation_was_set)."""
        skill = skills_map.get(name)
        if skill is None:
            return None, False

        extracted_parts = [str(v).strip() for v in args.values() if str(v).strip()]
        tool_query = " ".join(extracted_parts) if extracted_parts else original_query

        pending_triggered = False
        orig_set_pending = (extra_context or {}).get("set_pending_action")

        def _wrapped_set_pending(cb: Any) -> None:
            nonlocal pending_triggered
            pending_triggered = True
            if callable(orig_set_pending):
                orig_set_pending(cb, skill_name=name)

        context: dict[str, Any] = {
            "cfg": self.cfg,
            "responses": self.responses,
            "memory": self.memory,
            "brain": self,
            "lang": lang,
            "tool_args": args,
            "via_llm_tool": True,
        }
        if extra_context:
            context.update(extra_context)
        if callable(orig_set_pending):
            context["set_pending_action"] = _wrapped_set_pending

        try:
            logger.info("Executing agent tool '%s' with query=%r", name, tool_query)
            return skill.handler(tool_query, context), pending_triggered
        except Exception as exc:
            logger.exception("Tool '%s' failed during agent call: %s", name, exc)
            return get_response(self.responses, "system.error_generic", lang), False

    def _call_ollama(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": self.temperature,
                "num_predict": 120,
            },
        }
        if tools and self._tools_supported:
            payload["tools"] = tools

        resp = requests.post(
            f"{self.ollama_url}/api/chat",
            json=payload,
            timeout=90,
        )
        if resp.status_code == 400 and "tools" in payload:
            logger.info("Model %s rejected native tools; switching to text-tool fallback.", self.model)
            self._tools_supported = False
            payload.pop("tools", None)
            resp = requests.post(
                f"{self.ollama_url}/api/chat",
                json=payload,
                timeout=90,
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

    @staticmethod
    def _parse_tool_args(raw_args: Any) -> dict[str, Any]:
        if isinstance(raw_args, dict):
            return raw_args
        if isinstance(raw_args, str) and raw_args.strip():
            try:
                parsed = json.loads(raw_args)
                return parsed if isinstance(parsed, dict) else {"query": raw_args}
            except json.JSONDecodeError:
                return {"query": raw_args}
        return {}

    def respond(
        self,
        query: str,
        lang: str = "ta",
        skills: list[SkillSpec] | None = None,
        extra_context: dict[str, Any] | None = None,
    ) -> tuple[str, str | None]:
        """Run multi-step Ollama agent loop (up to 4 tool steps) or Gemini fallback."""
        skills_map = {s.name: s for s in (skills or [])}
        tools = self._skills_to_ollama_tools(skills)

        system_msg = self._build_system_message(
            query,
            lang,
            skills=skills,
            include_text_tools=not self._tools_supported,
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_msg}]
        messages.extend(self.memory.get_recent_messages())
        messages.append({"role": "user", "content": query})

        reply = ""
        used_skill: str | None = None

        try:
            for _step in range(4):
                data = self._call_ollama(messages, tools=tools or None)
                msg = data.get("message", {})
                tool_calls = msg.get("tool_calls") or []

                # Native Ollama tool_calls handling
                if tool_calls:
                    messages.append(msg)
                    last_output = ""
                    for call in tool_calls:
                        fn = call.get("function", {})
                        tool_name = str(fn.get("name", "")).strip()
                        args = self._parse_tool_args(fn.get("arguments"))
                        out, pending_set = self._execute_tool_call(
                            tool_name, args, skills_map, query, lang, extra_context
                        )
                        used_skill = tool_name
                        last_output = out or ""
                        if pending_set:
                            # Return confirmation prompt directly so user hears exact read-back
                            reply = last_output
                            break
                        messages.append({"role": "tool", "content": last_output})
                    if reply:
                        break
                    # For single simple skill call, return crisp template output if already concise
                    if len(tool_calls) == 1 and last_output and not self._looks_multi_step(query):
                        reply = last_output
                        break
                    continue

                content = str(msg.get("content", "")).strip()

                # Text-mode TOOL_CALL fallback for models like gemma3 without native tools
                text_match = _TEXT_TOOL_RE.search(content)
                if text_match and skills_map:
                    try:
                        call_obj = json.loads(text_match.group(1))
                        tool_name = str(call_obj.get("name", "")).strip()
                        tool_q = str(call_obj.get("query", query)).strip()
                        out, pending_set = self._execute_tool_call(
                            tool_name, {"query": tool_q}, skills_map, query, lang, extra_context
                        )
                        if out is not None:
                            used_skill = tool_name
                            if pending_set or not self._looks_multi_step(query):
                                reply = out
                                break
                            messages.append({"role": "assistant", "content": content})
                            messages.append({"role": "user", "content": f"Tool '{tool_name}' result: {out}\nNow continue or give final reply."})
                            continue
                    except Exception:
                        pass

                reply = content
                break
        except requests.Timeout as timeout_exc:
            logger.warning("Ollama timed out (%s)", timeout_exc)
            reply = (
                f"மன்னிக்கவும் சார், ஓலாமா ({self.model}) பதில் சொல்ல அதிக நேரம் எடுக்கிறது. மீண்டும் முயற்சிக்கவும்."
                if lang == "ta"
                else f"Sorry Sir, Ollama ({self.model}) took too long to respond. Please try again."
            )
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

    @staticmethod
    def _looks_multi_step(query: str) -> bool:
        lowered = query.lower()
        return any(
            sep in lowered
            for sep in (" and then ", " then ", " மற்றும் ", " அப்புறம் ", " apram ", " athukapram ")
        )
