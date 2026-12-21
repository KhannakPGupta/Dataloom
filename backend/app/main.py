"""FastAPI entry point for the Dataloom backend service."""

from typing import Callable

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db.repository import DataRepository, InMemoryRepository, SupabaseRepository
from app.routers import auth_router, templates_router


def create_app(
    settings: Settings | None = None,
    repository: DataRepository | None = None,
    http_client_factory: Callable[[], httpx.Client] | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="AI-powered autonomous website research and data collection backend.",
    )

    application.state.settings = cfg
    application.state.http_client_factory = http_client_factory
    if repository is not None:
        application.state.repository = repository
    elif cfg.is_supabase_configured:
        application.state.repository = SupabaseRepository(
            cfg, http_client_factory=http_client_factory
        )
    else:
        application.state.repository = InMemoryRepository()

    # Allow the companion website (localhost:5173) and Chrome extension pages to call the API.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_origin_regex=r"^chrome-extension://.*$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth_router.router)
    application.include_router(templates_router.router)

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
        """Report service readiness, AI mode, auth mode, and storage backend."""
        return {
            "status": "ok",
            "service": "dataloom-backend",
            "version": cfg.app_version,
            "environment": cfg.app_env,
            "ai_provider": cfg.effective_llm_provider,
            "mock_mode": cfg.is_mock_mode,
            "auth_mode": cfg.auth_mode,
            "storage_mode": cfg.storage_mode,
        }

    return application


app = create_app()
