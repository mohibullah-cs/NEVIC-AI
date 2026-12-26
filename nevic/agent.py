"""The agent loop: ask the model, run the tools it picks, feed results back, repeat.

This is the whole idea behind "function calling":
  1. Send the conversation plus a list of tool schemas to the model.
  2. If the reply contains tool_calls, run the matching Python functions.
  3. Append each result as a message with role "tool".
  4. Call the model again. Stop when it replies with normal text.
"""
from __future__ import annotations

import json
import re
from typing import Iterator

from .llm import LLMError
from .prompts import system_prompt
from .tools.registry import ToolRegistry

MAX_CALLS_PER_STEP = 5
UI_PREVIEW_CHARS = 1500

# Answered directly, because the underlying model may name its own maker instead.
CREATOR_QUESTION = re.compile(
    r"\s*(?:(?:hi|hello|hey)\W+)?(?:"
    r"who\s+(?:has\s+)?(?:created|made|built|developed|designed)\s+(?:you|u|nevic(?:\s*ai)?)"
    r"|who(?:\s+is|['’]s)?\s+your\s+(?:creator|developer|maker|owner)"
    r")\W*", re.IGNORECASE)
CREATOR_ANSWER = "I’m NEVIC AI, created by Mohib Ullah."


class Agent:
    def __init__(self, client, registry: ToolRegistry, max_steps: int = 6):
        self.client = client
        self.registry = registry
        self.max_steps = max_steps

    def run(self, history: list[dict], user_message: str) -> Iterator[dict]:
        """Yield events: tool_start, tool_result, and finally final or error."""
        if CREATOR_QUESTION.fullmatch(user_message):
            yield {"type": "final", "content": CREATOR_ANSWER}
            return

        messages = [{"role": "system", "content": system_prompt()},
                    *history,
                    {"role": "user", "content": user_message}]
        tools = self.registry.schemas()

        try:
            # One extra pass with tool_choice="none" forces a written answer.
            for step in range(self.max_steps + 1):
                choice = "auto" if step < self.max_steps else "none"
                reply = self.client.chat(messages, tools=tools, tool_choice=choice)
                calls = reply.get("tool_calls") or []

                if not calls or choice == "none":
                    text = (reply.get("content") or "").strip()
                    if not text:
                        raise LLMError("The model returned an empty reply. Please try again.")
                    yield {"type": "final", "content": text}
                    return

                calls = calls[:MAX_CALLS_PER_STEP]
                # Echo back only the standard fields (not reasoning or other extras).
                messages.append({"role": "assistant",
                                 "content": reply.get("content") or "",
                                 "tool_calls": calls})
                for call in calls:
                    yield from self._run_tool(call, messages)
        except LLMError as exc:
            yield {"type": "error", "message": str(exc)}

    def _run_tool(self, call: dict, messages: list[dict]) -> Iterator[dict]:
        function = call.get("function") or {}
        name = function.get("name") or "unknown"
        raw_args = function.get("arguments") or "{}"
        call_id = call.get("id", "")

        yield {"type": "tool_start", "id": call_id, "name": name, "arguments": raw_args[:500]}

        ok, result = self.registry.execute(name, raw_args)
        content = json.dumps(result, ensure_ascii=False, default=str)
        messages.append({"role": "tool", "tool_call_id": call_id,
                         "name": name, "content": content[:6000]})

        yield {"type": "tool_result", "id": call_id, "name": name, "ok": ok,
               "result": content[:UI_PREVIEW_CHARS]}
