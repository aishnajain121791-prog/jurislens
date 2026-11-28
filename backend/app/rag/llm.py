"""Configurable Gemini / OpenAI LLM client for structured legal research responses."""

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class MissingAPIKeyError(RuntimeError):
    """Raised when no LLM API key is configured for the active provider."""


class LLMGenerationError(RuntimeError):
    """Raised when an upstream LLM call fails or returns invalid output."""


@dataclass(frozen=True)
class StructuredAnswerPayload:
    """Parsed structured output returned by the LLM."""

    direct_answer: str
    explanation: str
    relevant_clause_text: str


class LLMClient(Protocol):
    """Protocol for answer generation LLM providers."""

    model_name: str

    def is_configured(self) -> bool:
        """Return True when a valid API key is configured."""

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        """Generate a validated JSON object from grounded prompts."""

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> StructuredAnswerPayload:
        """Generate structured JSON answer strictly from grounded prompts."""


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMGenerationError("LLM returned non-JSON structured output.") from exc

    if not isinstance(data, dict):
        raise LLMGenerationError("LLM structured output must be a JSON object.")
    return data


class ProviderLLMClient:
    """HTTP-based Gemini and OpenAI client supporting structured JSON output."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.provider = settings.llm_provider
        self.model_name = (
            settings.gemini_model
            if self.provider == "gemini"
            else settings.openai_model
        )

    def _active_api_key(self) -> str:
        if self.provider == "gemini":
            return self._settings.gemini_api_key.strip()
        return self._settings.openai_api_key.strip()

    def is_configured(self) -> bool:
        """Return True if the selected LLM provider has an API key set."""
        return bool(self._active_api_key())

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        """Call Gemini or OpenAI API and return parsed JSON object."""
        api_key = self._active_api_key()
        if not api_key:
            raise MissingAPIKeyError(
                "No LLM API key configured. Set GEMINI_API_KEY or OPENAI_API_KEY in .env."
            )

        if self.provider == "gemini":
            raw_text = self._call_gemini_text(api_key, system_prompt, user_prompt)
        else:
            raw_text = self._call_openai_text(api_key, system_prompt, user_prompt)
        return _parse_json_object(raw_text)

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> StructuredAnswerPayload:
        """Call Gemini or OpenAI API and parse structured JSON answer."""
        data = self.generate_json(system_prompt=system_prompt, user_prompt=user_prompt)
        return StructuredAnswerPayload(
            direct_answer=str(data.get("direct_answer", "")).strip(),
            explanation=str(data.get("explanation", "")).strip(),
            relevant_clause_text=str(data.get("relevant_clause_text", "")).strip(),
        )

    def _call_gemini_text(
        self,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._settings.gemini_model}:generateContent"
        )
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=45.0) as client:
                response = client.post(url, params={"key": api_key}, json=body)
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise LLMGenerationError("Gemini API request failed.") from exc

        try:
            return str(payload["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMGenerationError("Unexpected Gemini API response format.") from exc

    def _call_openai_text(
        self,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        url = "https://api.openai.com/v1/chat/completions"
        body = {
            "model": self._settings.openai_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=45.0) as client:
                response = client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=body,
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise LLMGenerationError("OpenAI API request failed.") from exc

        try:
            return str(payload["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMGenerationError("Unexpected OpenAI API response format.") from exc


def get_llm_client(settings: Settings) -> LLMClient:
    """Construct configured LLM client."""
    return ProviderLLMClient(settings)
