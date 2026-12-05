"""Async Ollama client for Qwen 3 8B structured brief analysis.

AI calls remain strictly inside backend services and are configured via
environment variables in app.core.config.settings.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.analysis import AnalyzeResponse, TO_BE_CONFIRMED

_SYSTEM_PROMPT = f"""You are BriefReady's requirements analyst.
Analyze the user's raw project request and return a single valid JSON object matching the required schema.

Strict rules:
1. Classify requirements into:
   - "confirmed": explicitly stated in the request.
   - "unclear": mentioned in the request but ambiguous or underspecified.
   - "missing": important project details absent from the request.
2. Every item in "confirmed" and "unclear" MUST include an "evidence" field containing an EXACT verbatim quote copied from the user's original request.
3. Never invent or paraphrase evidence. Items in "missing" must NOT have an evidence field.
4. Generate prioritized clarification "questions" ("high", "medium", or "low") linked to unclear or missing items.
5. Generate a "deliverables" checklist with status "confirmed" (only if directly supported by confirmed requirements) or "to_be_confirmed".
6. Generate "project_brief" using ONLY confirmed information. Any unresolved string field MUST be "{TO_BE_CONFIRMED}". Any unresolved list field MUST be ["{TO_BE_CONFIRMED}"].
7. Never silently turn an assumption into a confirmed requirement.
8. Return ONLY JSON with no markdown or commentary."""


class QwenClientError(Exception):
    """Base exception for Qwen / Ollama client failures."""


class OllamaUnavailableError(QwenClientError):
    """Raised when the Ollama service cannot be reached."""


class OllamaModelNotFoundError(QwenClientError):
    """Raised when the configured Ollama model is not installed."""


class OllamaTimeoutError(QwenClientError):
    """Raised when the Ollama request exceeds the configured timeout."""


class QwenInvalidResponseError(QwenClientError):
    """Raised when Ollama returns malformed or non-JSON output."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, stripping optional think tags or fences."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise QwenInvalidResponseError("Model returned invalid JSON.") from exc

    if not isinstance(parsed, dict):
        raise QwenInvalidResponseError("Model JSON output must be an object.")
    return parsed


class QwenClient:
    """Asynchronous HTTP client for calling Qwen via Ollama's /api/chat endpoint."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout if timeout is not None else settings.ollama_timeout
        self._http_client = http_client

    async def analyze_request(self, project_request: str) -> dict[str, Any]:
        """Send raw project request to Ollama /api/chat and return parsed JSON."""
        payload = {
            "model": self.model,
            "stream": False,
            "format": AnalyzeResponse.model_json_schema(),
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Analyze this project request:\n\n{project_request}",
                },
            ],
            "options": {"temperature": 0.1},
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
            raise OllamaTimeoutError(
                "AI analysis timed out while waiting for the local Ollama service."
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError(
                "Local Ollama service is unavailable. Ensure Ollama is running."
            ) from exc

        if response.status_code == 404:
            raise OllamaModelNotFoundError(
                f"Configured Ollama model '{self.model}' is not installed."
            )

        if response.status_code >= 400:
            error_text = ""
            try:
                error_body = response.json()
                error_text = str(error_body.get("error", ""))
            except ValueError:
                error_text = response.text

            if "not found" in error_text.lower():
                raise OllamaModelNotFoundError(
                    f"Configured Ollama model '{self.model}' is not installed."
                )
            raise QwenInvalidResponseError(
                "Ollama service returned an error response."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise QwenInvalidResponseError(
                "Ollama returned a non-JSON HTTP response."
            ) from exc

        message = body.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise QwenInvalidResponseError(
                "Ollama response did not contain message content."
            )

        return _extract_json_object(message["content"])
