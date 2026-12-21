"""Application configuration loaded safely from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Look for a .env file in backend/.env first, falling back to the repo root .env
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed runtime settings for the Dataloom backend."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # General server settings
    app_name: str = "Dataloom Backend"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production"] = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # AI provider settings (never returned in public API responses)
    llm_provider: Literal["mock", "gemini"] = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Supabase / Database settings (populated in Step 3)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    database_url: str = ""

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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
