"""Provider-neutral asynchronous LLM client.

All model calls in BriefReady go through this module. Provider, model, base URL,
timeout, and temperature are configured via environment variables in `settings`.
"""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

T = TypeVar("T", bound=BaseModel)


class LLMClientError(Exception):
    """Base exception for provider-neutral LLM client failures."""


class LLMUnavailableError(LLMClientError):
    """Raised when the configured LLM provider cannot be reached."""


class LLMModelNotFoundError(LLMClientError):
    """Raised when the configured model is unavailable or not installed."""


class LLMTimeoutError(LLMClientError):
    """Raised when the LLM request exceeds the configured timeout."""


class LLMInvalidResponseError(LLMClientError):
    """Raised when the LLM returns malformed JSON or schema-invalid output."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, stripping optional think tags or fences."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMInvalidResponseError("Model returned invalid JSON.") from exc

    if not isinstance(parsed, dict):
        raise LLMInvalidResponseError("Model JSON output must be an object.")
    return parsed


class LLMClient:
    """Provider-neutral async client supporting Ollama and OpenAI-compatible APIs."""

    def __init__(
        self,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        temperature: float | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider = (provider or settings.llm_provider).strip().lower()
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.model = model or settings.llm_model
        self.timeout = timeout if timeout is not None else settings.llm_timeout
        self.temperature = (
            temperature if temperature is not None else settings.llm_temperature
        )
        self._http_client = http_client

    async def generate_json(
        self,
        prompt: str,
        schema: type[T],
        system_prompt: str = "Return ONLY a valid JSON object matching the requested schema.",
    ) -> T:
        """Generate structured JSON from the configured LLM and validate with Pydantic."""
        json_schema = schema.model_json_schema()

        if self.provider == "ollama":
            raw_content = await self._call_ollama(prompt, system_prompt, json_schema)
        else:
            raise LLMUnavailableError(
                f"Unsupported LLM_PROVIDER '{self.provider}'. Configure 'ollama' or a supported adapter."
            )

        parsed_dict = _extract_json_object(raw_content)
        try:
            return schema.model_validate(parsed_dict)
        except ValidationError as exc:
            raise LLMInvalidResponseError(
                "Model output did not match the expected Pydantic schema."
            ) from exc

    async def _call_ollama(
        self,
        prompt: str,
        system_prompt: str,
        json_schema: dict[str, Any],
    ) -> str:
        """Execute an async chat completion against Ollama /api/chat."""
        payload = {
            "model": self.model,
            "stream": False,
            "format": json_schema,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": self.temperature},
        }

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    timeout=self.timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/api/chat",
                        json=payload,
                    )
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                "AI analysis timed out while waiting for the LLM service."
            ) from exc
        except httpx.RequestError as exc:
            raise LLMUnavailableError(
                "LLM service is unavailable. Ensure the configured provider is running."
            ) from exc

        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Configured model '{self.model}' was not found on the LLM provider."
            )

        if response.status_code >= 400:
            error_text = ""
            try:
                error_body = response.json()
                error_text = str(error_body.get("error", ""))
            except ValueError:
                error_text = response.text

            if "not found" in error_text.lower():
                raise LLMModelNotFoundError(
                    f"Configured model '{self.model}' was not found on the LLM provider."
                )
            raise LLMInvalidResponseError("LLM provider returned an error response.")

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMInvalidResponseError("LLM provider returned non-JSON HTTP output.") from exc

        message = body.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LLMInvalidResponseError("LLM response did not contain message content.")

        return message["content"]


_default_client = LLMClient()


async def generate_json(
    prompt: str,
    schema: type[T],
    system_prompt: str = "Return ONLY a valid JSON object matching the requested schema.",
) -> T:
    """Module-level helper calling the default provider-neutral LLMClient."""
    return await _default_client.generate_json(
        prompt=prompt,
        schema=schema,
        system_prompt=system_prompt,
    )
