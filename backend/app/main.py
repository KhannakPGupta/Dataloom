"""FastAPI entry point for the Dataloom backend service."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="AI-powered autonomous website research and data collection backend.",
    )

    # Allow the companion website (localhost:5173) and Chrome extension pages to call the API.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_origin_regex=r"^chrome-extension://.*$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/", tags=["system"])
    def root() -> dict[str, str]:
        return {
            "service": cfg.app_name,
            "version": cfg.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    @application.get("/health", tags=["system"])
    def health_check() -> dict[str, str | bool]:
        """Report service readiness and whether AI is running in mock or live mode."""
        return {
            "status": "ok",
            "service": "dataloom-backend",
            "version": cfg.app_version,
            "environment": cfg.app_env,
            "ai_provider": cfg.effective_llm_provider,
            "mock_mode": cfg.is_mock_mode,
        }

    return application


app = create_app()
