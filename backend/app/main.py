"""FastAPI entry point for the Dataloom backend service."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db.database import Base, create_db_engine, create_session_factory
from app.db.repository import SQLRepository
from app.engine.llm_client import LLMClient, build_llm_client
from app.engine.orchestrator import ResearchOrchestrator
from app.routers import auth_router, research_router, templates_router, workbooks_router


def create_app(
    settings: Settings | None = None,
    llm_client: LLMClient | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    # Initialize SQLAlchemy engine (SQLite locally, Neon Postgres when DATABASE_URL is set)
    engine = create_db_engine(cfg.normalized_database_url)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)
    repository = SQLRepository(session_factory)
    ai_client = llm_client or build_llm_client(cfg)
    orchestrator = ResearchOrchestrator(
        settings=cfg,
        llm_client=ai_client,
        repository=repository,
    )

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="AI-powered autonomous website research and data collection backend.",
    )

    application.state.settings = cfg
    application.state.db_engine = engine
    application.state.repository = repository
    application.state.llm_client = ai_client
    application.state.orchestrator = orchestrator

    # Allow the companion website and Chrome extension pages to call the API.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_origin_regex=r"^chrome-extension://.*$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "X-Dataloom-Workbook-Id"],
    )

    application.include_router(auth_router.router)
    application.include_router(templates_router.router)
    application.include_router(research_router.router)
    application.include_router(workbooks_router.router)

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
        """Report service readiness, AI mode, auth mode, and active database engine."""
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
