"""Stateless FastAPI entry point for the Dataloom zero-storage backend service."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.engine.llm_client import LLMClient, build_llm_client
from app.engine.orchestrator import ResearchOrchestrator
from app.rate_limit import InMemoryRateLimiter
from app.routers import research_router


def create_app(
    settings: Settings | None = None,
    llm_client: LLMClient | None = None,
) -> FastAPI:
    """Build and configure the stateless zero-storage FastAPI application instance."""
    cfg = settings or get_settings()
    ai_client = llm_client or build_llm_client(cfg)
    orchestrator = ResearchOrchestrator(settings=cfg, llm_client=ai_client)
    rate_limiter = InMemoryRateLimiter(
        max_requests=cfg.rate_limit_plans_per_hour,
        window_seconds=3600,
    )

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Stateless, zero-storage AI backend for Dataloom's autonomous website "
            "research Chrome extension."
        ),
    )

    application.state.settings = cfg
    application.state.llm_client = ai_client
    application.state.orchestrator = orchestrator
    application.state.rate_limiter = rate_limiter

    # Allow Chrome extension origins and configured local origins.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_origin_regex=r"^chrome-extension://.*$",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "Content-Disposition",
            "X-Dataloom-Storage",
            "X-Dataloom-Forgotten",
        ],
    )

    application.include_router(research_router.router)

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
        """Report service readiness, AI mode, and zero-storage stateless status."""
        return {
            "status": "ok",
            "service": "dataloom-backend",
            "version": cfg.app_version,
            "environment": cfg.app_env,
            "ai_provider": ai_client.provider_name,
            "mock_mode": ai_client.is_mock,
            "auth_mode": cfg.auth_mode,
            "storage_mode": cfg.storage_mode,
        }

    return application


app = create_app()
