"""Application configuration loaded safely from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed runtime settings for the stateless Dataloom backend."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # General server settings
    app_name: str = "Dataloom Backend"
    app_version: str = "0.3.0"
    app_env: Literal["development", "staging", "production"] = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # AI provider settings (never returned in public API responses)
    llm_provider: Literal["mock", "gemini"] = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Stateless safety limits (in-memory only, zero persistent storage)
    rate_limit_plans_per_hour: int = 20
    session_ttl_minutes: int = 60

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def effective_llm_provider(self) -> Literal["mock", "gemini"]:
        """Fall back transparently to mock mode if Gemini is selected without a key."""
        if self.llm_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        return "mock"

    @property
    def is_mock_mode(self) -> bool:
        """True whenever Dataloom is operating in offline development mock mode."""
        return self.effective_llm_provider == "mock"

    @property
    def storage_mode(self) -> Literal["ephemeral_memory"]:
        """Zero-storage mode: tasks exist only in RAM during active runs."""
        return "ephemeral_memory"

    @property
    def auth_mode(self) -> Literal["none"]:
        """Zero-login extension mode."""
        return "none"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
