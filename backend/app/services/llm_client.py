"""Provider-neutral asynchronous LLM client.

All model calls in BriefReady go through this module. Provider, model, base URL,
timeout, temperature, and thinking behavior are configured via `settings`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMClientError(Exception):
    """Base exception for provider-neutral LLM client failures."""


class LLMUnavailableError(LLMClientError):
    """Raised when the configured LLM provider cannot be reached."""


class LLMRateLimitError(LLMUnavailableError):
    """Raised when the configured LLM provider rate-limits requests."""


class LLMModelNotFoundError(LLMClientError):
    """Raised when the configured model is unavailable or not installed."""


class LLMTimeoutError(LLMClientError):
    """Raised when the LLM request exceeds the configured timeout."""


class LLMInvalidResponseError(LLMClientError):
    """Raised when the LLM returns malformed JSON or schema-invalid output."""


def _strip_reasoning_blocks(raw_text: str) -> str:
    """Remove complete, orphaned, or truncated <think> reasoning prefixes safely."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE)
    # Strip leading text ending with an orphaned closing </think> tag
    if "</think>" in cleaned.lower():
        cleaned = re.sub(r"^.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    # Discard unclosed <think> tail so truncated reasoning never leaks into JSON parsing
    if "<think>" in cleaned.lower():
        cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


def _unwrap_markdown_fence(text: str) -> str:
    """Extract content from a complete markdown code fence if present."""
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, handling Qwen reasoning tags and prose."""
    if not raw_text or not raw_text.strip():
        raise LLMInvalidResponseError("Model returned empty output.")

    cleaned = _strip_reasoning_blocks(raw_text)
    if not cleaned:
        raise LLMInvalidResponseError("Model output contained only reasoning without JSON.")

    candidate = _unwrap_markdown_fence(cleaned)

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        first_brace = candidate.find("{")
        if first_brace == -1:
            raise LLMInvalidResponseError("Model returned invalid JSON.")

        decoder = json.JSONDecoder()
        try:
            parsed, end_idx = decoder.raw_decode(candidate, first_brace)
        except json.JSONDecodeError as exc:
            raise LLMInvalidResponseError("Model returned invalid or truncated JSON.") from exc

        trailing = candidate[end_idx:].strip()
        if trailing and trailing[0] in (",", "]", "}", ":"):
            raise LLMInvalidResponseError("Model returned malformed trailing JSON tokens.")

    if not isinstance(parsed, dict):
        raise LLMInvalidResponseError("Model JSON output must be an object.")
    return parsed


def _is_unsupported_think_error(status_code: int, error_text: str) -> bool:
    """Return True when Ollama rejects the `think` parameter as unsupported."""
    if status_code not in (400, 422):
        return False
    lower = error_text.lower()
    return "think" in lower and "not found" not in lower


_GEMINI_STRIPPED_SCHEMA_KEYS = {
    "$defs",
    "$schema",
    "title",
    "default",
    "additionalProperties",
}


def _resolve_schema_node(
    node: Any,
    defs: dict[str, Any],
    seen_refs: frozenset[str],
) -> Any:
    """Recursively inline `$ref` entries and strip unsupported JSON Schema keywords."""
    if isinstance(node, list):
        return [_resolve_schema_node(item, defs, seen_refs) for item in node]
    if not isinstance(node, dict):
        return node

    ref = node.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/$defs/"):
        def_name = ref[len("#/$defs/") :]
        if def_name in defs and def_name not in seen_refs:
            merged = dict(defs[def_name])
            for k, v in node.items():
                if k != "$ref":
                    merged[k] = v
            return _resolve_schema_node(merged, defs, seen_refs | {def_name})

    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key in _GEMINI_STRIPPED_SCHEMA_KEYS:
            continue
        cleaned[key] = _resolve_schema_node(value, defs, seen_refs)

    any_of = cleaned.get("anyOf")
    if isinstance(any_of, list) and len(any_of) == 2:
        non_null = [b for b in any_of if isinstance(b, dict) and b.get("type") != "null"]
        has_null = any(isinstance(b, dict) and b.get("type") == "null" for b in any_of)
        if has_null and len(non_null) == 1:
            target = dict(non_null[0])
            if isinstance(target.get("type"), str):
                target["type"] = [target["type"], "null"]
                cleaned.pop("anyOf", None)
                for k, v in target.items():
                    cleaned[k] = v

    return cleaned


def _prepare_gemini_json_schema(json_schema: dict[str, Any]) -> dict[str, Any]:
    """Convert a Pydantic JSON schema into a clean Gemini-compatible schema."""
    defs = json_schema.get("$defs")
    defs_dict = defs if isinstance(defs, dict) else {}
    resolved = _resolve_schema_node(json_schema, defs_dict, frozenset())
    return resolved if isinstance(resolved, dict) else {}


class LLMClient:
    """Provider-neutral async client supporting Ollama and Gemini structured JSON."""

    def __init__(
        self,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        temperature: float | None = None,
        http_client: httpx.AsyncClient | None = None,
        think: bool | None = None,
        api_key: str | None = None,
        max_retries: int | None = None,
        retry_backoff_seconds: float | None = None,
    ) -> None:
        self.provider = (provider or settings.llm_provider).strip().lower()
        if base_url is not None:
            self.base_url = base_url.rstrip("/")
        elif self.provider == "gemini":
            self.base_url = settings.gemini_base_url.rstrip("/")
        else:
            self.base_url = settings.llm_base_url.rstrip("/")
        self.model = model or settings.llm_model
        self.timeout = timeout if timeout is not None else settings.llm_timeout
        self.temperature = (
            temperature if temperature is not None else settings.llm_temperature
        )
        self.think = settings.llm_think if think is None else think
        if api_key is not None:
            self.api_key = api_key.strip()
        elif self.provider == "gemini":
            self.api_key = settings.gemini_api_key.strip()
        else:
            self.api_key = ""
        self.max_retries = max(
            0, max_retries if max_retries is not None else settings.llm_max_retries
        )
        self.retry_backoff_seconds = max(
            0.0,
            retry_backoff_seconds
            if retry_backoff_seconds is not None
            else settings.llm_retry_backoff_seconds,
        )
        self._http_client = http_client
        self._ollama_supports_think = True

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
        elif self.provider == "gemini":
            raw_content = await self._call_gemini(prompt, system_prompt, json_schema)
        else:
            raise LLMUnavailableError(
                f"Unsupported LLM_PROVIDER '{self.provider}'. Configure 'ollama' or 'gemini'."
            )

        parsed_dict = _extract_json_object(raw_content)
        try:
            return schema.model_validate(parsed_dict)
        except ValidationError as exc:
            raise LLMInvalidResponseError(
                "Model output did not match the expected Pydantic schema."
            ) from exc

    async def _post_ollama(
        self,
        payload: dict[str, Any],
    ) -> httpx.Response:
        """Send a single POST request to Ollama `/api/chat` using injected or transient client."""
        url = f"{self.base_url}/api/chat"
        try:
            if self._http_client is not None:
                return await self._http_client.post(
                    url,
                    json=payload,
                    timeout=self.timeout,
                )
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                return await client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                "AI analysis timed out while waiting for the LLM service."
            ) from exc
        except httpx.RequestError as exc:
            raise LLMUnavailableError(
                "LLM service is unavailable. Ensure the configured provider is running."
            ) from exc

    async def _call_ollama(
        self,
        prompt: str,
        system_prompt: str,
        json_schema: dict[str, Any],
    ) -> str:
        """Execute an async chat completion against Ollama /api/chat."""
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "format": json_schema,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": self.temperature},
        }
        if self._ollama_supports_think:
            payload["think"] = self.think

        response = await self._post_ollama(payload)

        if response.status_code >= 400 and "think" in payload:
            error_text = self._safe_error_text(response)
            if _is_unsupported_think_error(response.status_code, error_text):
                logger.info(
                    "Ollama rejected `think` option (status=%d); retrying without `think`.",
                    response.status_code,
                )
                self._ollama_supports_think = False
                fallback_payload = {k: v for k, v in payload.items() if k != "think"}
                response = await self._post_ollama(fallback_payload)

        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Configured model '{self.model}' was not found on the LLM provider."
            )

        if response.status_code >= 400:
            error_text = self._safe_error_text(response)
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

    def _retry_delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        """Compute bounded exponential backoff delay, honoring numeric Retry-After when present."""
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    return max(0.0, min(float(retry_after.strip()), 10.0))
                except ValueError:
                    pass
        return self.retry_backoff_seconds * (2**attempt)

    async def _post_gemini(
        self,
        payload: dict[str, Any],
    ) -> httpx.Response:
        """Send a single POST request to Gemini `generateContent` using injected or transient client."""
        url = f"{self.base_url}/v1beta/models/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        try:
            if self._http_client is not None:
                return await self._http_client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                return await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                "AI analysis timed out while waiting for the LLM service."
            ) from exc
        except httpx.RequestError as exc:
            raise LLMUnavailableError(
                "LLM service is unavailable. Ensure the configured provider is reachable."
            ) from exc

    async def _call_gemini(
        self,
        prompt: str,
        system_prompt: str,
        json_schema: dict[str, Any],
    ) -> str:
        """Execute an async structured JSON completion against Gemini `generateContent`."""
        if not self.api_key:
            raise LLMUnavailableError(
                "GEMINI_API_KEY is not configured for LLM_PROVIDER=gemini."
            )

        gemini_schema = _prepare_gemini_json_schema(json_schema)
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
                "responseJsonSchema": gemini_schema,
            },
        }

        response: httpx.Response | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._post_gemini(payload)
            except (LLMTimeoutError, LLMUnavailableError) as exc:
                if attempt < self.max_retries:
                    delay = self._retry_delay(attempt)
                    logger.warning(
                        "Gemini transport failure (%s); retrying attempt %d/%d.",
                        type(exc).__name__,
                        attempt + 1,
                        self.max_retries,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                raise

            if response.status_code == 429:
                if attempt < self.max_retries:
                    delay = self._retry_delay(attempt, response)
                    logger.warning(
                        "Gemini API rate-limited (429); retrying attempt %d/%d.",
                        attempt + 1,
                        self.max_retries,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                raise LLMRateLimitError(
                    "Gemini API rate limit exceeded. Please try again later."
                )

            if response.status_code in (500, 502, 503, 504):
                if attempt < self.max_retries:
                    delay = self._retry_delay(attempt, response)
                    logger.warning(
                        "Gemini transient server error (%d); retrying attempt %d/%d.",
                        response.status_code,
                        attempt + 1,
                        self.max_retries,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                raise LLMUnavailableError(
                    "Gemini service is temporarily unavailable. Please try again later."
                )

            break

        assert response is not None

        if response.status_code in (401, 403):
            raise LLMUnavailableError(
                "Gemini API authentication failed. Check GEMINI_API_KEY configuration."
            )

        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Configured model '{self.model}' was not found on the LLM provider."
            )

        if response.status_code >= 400:
            error_text = self._safe_error_text(response)
            if "not found" in error_text.lower():
                raise LLMModelNotFoundError(
                    f"Configured model '{self.model}' was not found on the LLM provider."
                )
            raise LLMInvalidResponseError("LLM provider returned an error response.")

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMInvalidResponseError("LLM provider returned non-JSON HTTP output.") from exc

        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise LLMInvalidResponseError(
                "Gemini response did not include any output candidates."
            )

        first = candidates[0]
        if not isinstance(first, dict):
            raise LLMInvalidResponseError("Gemini candidate entry had unexpected structure.")

        content = first.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list) or not parts:
            raise LLMInvalidResponseError("Gemini candidate did not contain content parts.")

        text_chunks = [
            part["text"]
            for part in parts
            if isinstance(part, dict)
            and isinstance(part.get("text"), str)
            and not part.get("thought")
        ]
        combined = "".join(text_chunks).strip()
        if not combined:
            raise LLMInvalidResponseError("Gemini response contained no text output.")

        return combined

    @staticmethod
    def _safe_error_text(response: httpx.Response) -> str:
        """Extract error text from an HTTP error response without propagating secrets."""
        try:
            error_body = response.json()
            if isinstance(error_body, dict):
                return str(error_body.get("error", ""))
        except ValueError:
            pass
        return response.text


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
