"""Application configuration loaded safely from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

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
    app_version: str = "0.2.0"
    app_env: Literal["development", "staging", "production"] = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # AI provider settings (never returned in public API responses)
    llm_provider: Literal["mock", "gemini"] = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Database (SQLite locally; Neon Postgres via DATABASE_URL when deployed)
    database_url: str = f"sqlite:///{(_BACKEND_DIR / 'dataloom.db').as_posix()}"

    # Built-in JWT authentication settings
    jwt_secret_key: str = "dataloom-dev-jwt-secret-change-before-deploying-32b"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # Local-only auth bypass (automatically disabled when app_env == "production")
    dev_auth_bypass: bool = False

    # Research agent defaults & safety limits
    default_max_pages: int = 25
    default_max_duration_seconds: int = 300
    max_allowed_pages: int = 100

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
    def normalized_database_url(self) -> str:
        """Normalize postgres:// URLs from cloud providers for SQLAlchemy + psycopg."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def storage_mode(self) -> Literal["postgres", "sqlite"]:
        """Report active database engine without exposing connection credentials."""
        url = self.normalized_database_url
        return "postgres" if url.startswith("postgresql") else "sqlite"

    @property
    def is_dev_auth_bypass_active(self) -> bool:
        """Allow dev auth bypass strictly in development mode."""
        return self.app_env == "development" and self.dev_auth_bypass

    @property
    def auth_mode(self) -> Literal["jwt", "dev_bypass"]:
        """Describe how incoming requests are authenticated."""
        return "dev_bypass" if self.is_dev_auth_bypass_active else "jwt"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
