"""FastAPI route definitions for CodeDNA API v1."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status

from .errors import BackgroundJobsUnavailableError
from .jobs import JobStore
from .runtime import is_serverless_mode
from .schemas import (
    AnalysisRequest,
    ComplexityRequest,
    DebtRequest,
    DependencyRequest,
    ErrorResponse,
    EvolutionRequest,
    FullAnalysisResponse,
    JobStatusResponse,
    ScanRequest,
)
from .service import AnalysisOrchestrator

router = APIRouter(
    prefix="/api/v1",
    tags=["analysis"],
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)


def get_orchestrator(request: Request) -> AnalysisOrchestrator:
    """Resolve the application-scoped :class:`AnalysisOrchestrator`."""
    return request.app.state.orchestrator


def get_job_store(request: Request) -> JobStore:
    """Resolve the application-scoped :class:`JobStore`."""
    if is_serverless_mode() or request.app.state.job_store is None:
        raise BackgroundJobsUnavailableError(
            "Background jobs are unavailable in serverless mode because in-memory state "
            "does not persist across invocations. Use synchronous POST /api/v1/analyze instead."
        )
    return request.app.state.job_store


@router.post("/analyze", response_model=FullAnalysisResponse)
def analyze_repository(
    payload: AnalysisRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> FullAnalysisResponse:
    """Run all requested CodeDNA analysis modules synchronously."""
    return orchestrator.run_analysis(payload)


@router.post("/scan")
def scan_only(
    payload: ScanRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run Module 1 (Repository Scanner) only."""
    return orchestrator.run_scan(payload)


@router.post("/complexity")
def complexity_only(
    payload: ComplexityRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run Module 2 (Complexity Analyzer) on scanned Python files."""
    return orchestrator.run_complexity(payload)


@router.post("/dependencies")
def dependencies_only(
    payload: DependencyRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run Module 3 (Dependency Mapper) on scanned Python files."""
    return orchestrator.run_dependencies(payload)


@router.post("/evolution")
def evolution_only(
    payload: EvolutionRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run Module 4 (Git Evolution Analyzer)."""
    return orchestrator.run_evolution(payload)


@router.post("/debt")
def debt_only(
    payload: DebtRequest,
    orchestrator: AnalysisOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run Module 5 (Technical Debt Analyzer) on scanned Python files."""
    return orchestrator.run_debt(payload)


@router.post(
    "/jobs",
    response_model=JobStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_analysis_job(
    payload: AnalysisRequest,
    job_store: JobStore = Depends(get_job_store),
) -> JobStatusResponse:
    """Queue a repository analysis job in the background worker pool."""
    return job_store.submit(payload)


@router.get("/jobs", response_model=list[JobStatusResponse])
def list_analysis_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    job_store: JobStore = Depends(get_job_store),
) -> list[JobStatusResponse]:
    """List recent background analysis jobs (newest first)."""
    return job_store.list_jobs(limit=limit)


@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    responses={404: {"model": ErrorResponse}},
)
def get_analysis_job_status(
    job_id: str,
    job_store: JobStore = Depends(get_job_store),
) -> JobStatusResponse:
    """Retrieve status and stage progress for a background analysis job."""
    return job_store.get_status(job_id)


@router.get(
    "/jobs/{job_id}/result",
    response_model=FullAnalysisResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def get_analysis_job_result(
    job_id: str,
    job_store: JobStore = Depends(get_job_store),
) -> FullAnalysisResponse:
    """Retrieve the completed output of a background analysis job."""
    return job_store.get_result(job_id)
