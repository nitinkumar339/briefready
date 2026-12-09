"""Application configuration loaded from environment variables."""

from pathlib import Path
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_BACKEND_ENV_FILE = _BACKEND_DIR / ".env"
_LOCALHOST_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


class Settings(BaseSettings):
    """Runtime settings for the BriefReady FastAPI backend.

    Configuration values are read from environment variables or a local .env
    file excluded from version control.
    """

    app_env: str = "development"
    llm_provider: str = "ollama"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:8b"
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    llm_timeout: float = 120.0
    llm_temperature: float = 0.0
    llm_think: bool = False
    llm_max_retries: int = 2
    llm_retry_backoff_seconds: float = 1.0
    allow_local_llm_in_production: bool = False
    question_llm_phrasing_enabled: bool = False
    max_input_chars: int = 5000
    max_client_answers: int = 20
    max_client_answer_chars: int = 2000
    max_total_client_answer_chars: int = 10000
    allowed_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=(_BACKEND_ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env.strip().lower() == "production"

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        origins: list[str] = []
        for raw_origin in self.allowed_origins.split(","):
            origin = raw_origin.strip().rstrip("/")
            if origin:
                origins.append(origin)
        if self.is_production:
            return [origin for origin in origins if origin != "*"]
        return origins

    def validate_production_config(self) -> None:
        """Ensure production deployments do not rely on localhost defaults or wildcard CORS."""
        if not self.is_production:
            return

        provider = self.llm_provider.strip().lower()
        if not provider or not self.llm_model.strip():
            raise ValueError("LLM_PROVIDER and LLM_MODEL must be configured in production.")

        if provider == "gemini":
            if not self.gemini_api_key.strip():
                raise ValueError(
                    "GEMINI_API_KEY must be configured when LLM_PROVIDER=gemini in production."
                )
            parsed_gemini = urlparse(self.gemini_base_url.strip())
            if parsed_gemini.scheme not in ("http", "https") or not parsed_gemini.netloc:
                raise ValueError(
                    "GEMINI_BASE_URL must be a valid http/https URL in production."
                )
            if (parsed_gemini.hostname or "").lower() in _LOCALHOST_HOSTS:
                raise ValueError(
                    "Production GEMINI_BASE_URL must not point to a localhost development address."
                )
        else:
            parsed_llm = urlparse(self.llm_base_url.strip())
            if parsed_llm.scheme not in ("http", "https") or not parsed_llm.netloc:
                raise ValueError("LLM_BASE_URL must be a valid http/https URL in production.")
            if (
                not self.allow_local_llm_in_production
                and (parsed_llm.hostname or "").lower() in _LOCALHOST_HOSTS
            ):
                raise ValueError(
                    "Production LLM_BASE_URL must not point to a localhost development address."
                )

        raw_origins = [
            origin.strip().rstrip("/")
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]
        if not raw_origins or "*" in raw_origins:
            raise ValueError(
                "Production ALLOWED_ORIGINS must list explicit frontend origins without wildcards."
            )
        for origin in raw_origins:
            parsed_origin = urlparse(origin)
            if parsed_origin.scheme not in ("http", "https") or not parsed_origin.netloc:
                raise ValueError(
                    f"Invalid CORS origin configured for production: '{origin}'."
                )
            if (parsed_origin.hostname or "").lower() in _LOCALHOST_HOSTS:
                raise ValueError(
                    "Production ALLOWED_ORIGINS must not rely on localhost development defaults."
                )


settings = Settings()
