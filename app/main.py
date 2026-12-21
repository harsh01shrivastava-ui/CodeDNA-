"""FastAPI application entrypoint for CodeDNA (local development phase)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    AnalysisOrchestrator,
    DEFAULT_MAX_JOBS,
    DEFAULT_MAX_WORKERS,
    HealthResponse,
    JobStore,
    RuntimeFeatures,
    get_runtime_features,
    is_serverless_mode,
    register_exception_handlers,
    router as api_v1_router,
)

APP_TITLE = "CodeDNA API"
APP_VERSION = "1.0.0"
CORS_ORIGINS_ENV_VAR = "CODEDNA_CORS_ORIGINS"

DEFAULT_LOCAL_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def _resolve_cors_origins(cors_origins: Iterable[str] | None) -> list[str]:
    if cors_origins is not None:
        return [origin.strip() for origin in cors_origins if origin.strip()]
    raw = os.getenv(CORS_ORIGINS_ENV_VAR, "")
    if raw.strip():
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    return list(DEFAULT_LOCAL_CORS_ORIGINS)


def create_app(
    *,
    allowed_roots: Iterable[str | Path] | None = None,
    cors_origins: Iterable[str] | None = None,
    max_workers: int = DEFAULT_MAX_WORKERS,
    max_jobs: int = DEFAULT_MAX_JOBS,
) -> FastAPI:
    """Create and configure a CodeDNA FastAPI application instance."""
    orchestrator = AnalysisOrchestrator(allowed_roots=allowed_roots)
    serverless = is_serverless_mode()
    job_store: JobStore | None = (
        None
        if serverless
        else JobStore(
            orchestrator=orchestrator,
            max_workers=max_workers,
            max_jobs=max_jobs,
        )
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if job_store is not None:
                job_store.shutdown(wait=True)

    application = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        description=(
            "Unified local backend API integrating CodeDNA's Repository Scanner, "
            "Complexity Analyzer, Dependency Mapper, Git Evolution Analyzer, "
            "and Technical Debt Analyzer."
        ),
        lifespan=lifespan,
    )
    application.state.orchestrator = orchestrator
    application.state.job_store = job_store

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_cors_origins(cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    register_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health_check() -> HealthResponse:
        """Return API liveness metadata and runtime feature flags."""
        return HealthResponse(
            status="ok",
            service=APP_TITLE,
            version=APP_VERSION,
            features=RuntimeFeatures(**get_runtime_features()),
        )

    application.include_router(api_v1_router)
    return application


app = create_app()
