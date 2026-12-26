"""A small Groq chat-completions client built directly on HTTP.

No SDK and no framework, so you can see exactly what is sent and received.
"""
from __future__ import annotations

import time

import requests

from .config import Settings


class LLMError(Exception):
    """An error whose message is safe and useful to show to the user."""


class GroqClient:
    MAX_ATTEMPTS = 3
    MAX_RETRY_WAIT = 20  # seconds; longer rate-limit waits are reported instead

    def __init__(self, settings: Settings, session: requests.Session | None = None,
                 sleep=time.sleep):
        self.settings = settings
        self.session = session or requests.Session()
        self.sleep = sleep

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             tool_choice: str = "auto") -> dict:
        """Send one request and return the assistant message from the reply."""
        if not self.settings.has_api_key:
            raise LLMError("No Groq API key. Add GROQ_API_KEY to your .env file and restart.")

        payload: dict = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": 0.3,
            "max_completion_tokens": 2048,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        if self.settings.model.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"
            payload["include_reasoning"] = False

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            last = attempt == self.MAX_ATTEMPTS
            try:
                response = self.session.post(
                    f"{self.settings.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
                    json=payload,
                    timeout=(10, 90),
                )
            except requests.Timeout:
                if last:
                    raise LLMError("Groq took too long to respond. Please try again.") from None
                continue
            except requests.RequestException:
                if last:
                    raise LLMError("Could not reach Groq. Check your internet connection.") from None
                self.sleep(attempt)
                continue

            if response.status_code == 200:
                try:
                    return response.json()["choices"][0]["message"]
                except (ValueError, KeyError, IndexError, TypeError):
                    raise LLMError("Groq returned a response NEVIC could not read.") from None

            code, detail = self._error_details(response)
            status = response.status_code

            # The model sometimes writes a malformed tool call; a retry usually fixes it.
            if status == 400 and self._is_bad_tool_call(code, detail) and not last:
                payload["temperature"] = 0.1
                continue
            if status == 429:
                wait = self._retry_after(response, attempt)
                if not last and wait <= self.MAX_RETRY_WAIT:
                    self.sleep(wait)
                    continue
                raise LLMError(f"Groq rate limit reached. Try again in about {int(wait) + 1} seconds.")
            if status >= 500 and not last:
                self.sleep(attempt)
                continue
            raise LLMError(self._friendly_message(status, detail))

        raise LLMError("Groq request failed. Please try again.")

    @staticmethod
    def _error_details(response) -> tuple[str, str]:
        try:
            error = response.json()["error"]
            return str(error.get("code") or ""), str(error.get("message") or "")
        except (ValueError, KeyError, TypeError, AttributeError):
            return "", ""

    @staticmethod
    def _is_bad_tool_call(code: str, detail: str) -> bool:
        text = f"{code} {detail}".lower()
        return any(s in text for s in ("tool_use_failed", "invalid tool call",
                                       "failed to call a function", "tool call validation"))

    @staticmethod
    def _retry_after(response, attempt: int) -> float:
        try:
            return max(0.0, float(response.headers.get("retry-after", "")))
        except ValueError:
            return float(2 ** attempt)

    def _friendly_message(self, status: int, detail: str) -> str:
        if status == 401:
            return "Groq rejected your API key. Check GROQ_API_KEY in .env."
        if status == 404:
            return (f"Model '{self.settings.model}' is not available. "
                    "Set GROQ_MODEL in .env to a model listed at console.groq.com/docs/models.")
        if status == 413:
            return "The conversation is too large for your Groq limits. Start a new chat."
        if status >= 500:
            return "Groq is having trouble right now. Please try again shortly."
        return f"Groq error {status}: {detail[:300] or 'request failed'}"
