"""FastAPI integration layer for CodeDNA."""

from .errors import (
    JobNotFoundError,
    JobNotReadyError,
    RepositoryPathNotAllowedError,
    build_error_payload,
    register_exception_handlers,
)
from .jobs import DEFAULT_MAX_JOBS, DEFAULT_MAX_WORKERS, JobStore
from .routes import router
from .schemas import (
    ALL_MODULES,
    AnalysisRequest,
    AnalysisSummary,
    ComplexityOptions,
    ComplexityRequest,
    DebtOptions,
    DebtRequest,
    DependencyOptions,
    DependencyRequest,
    ErrorDetail,
    ErrorResponse,
    EvolutionOptions,
    EvolutionRequest,
    FullAnalysisResponse,
    HealthResponse,
    JobStatusResponse,
    ScanRequest,
)
from .service import ALLOWED_ROOTS_ENV_VAR, AnalysisOrchestrator, parse_allowed_roots

__all__ = [
    "ALL_MODULES",
    "ALLOWED_ROOTS_ENV_VAR",
    "AnalysisOrchestrator",
    "AnalysisRequest",
    "AnalysisSummary",
    "ComplexityOptions",
    "ComplexityRequest",
    "DEFAULT_MAX_JOBS",
    "DEFAULT_MAX_WORKERS",
    "DebtOptions",
    "DebtRequest",
    "DependencyOptions",
    "DependencyRequest",
    "ErrorDetail",
    "ErrorResponse",
    "EvolutionOptions",
    "EvolutionRequest",
    "FullAnalysisResponse",
    "HealthResponse",
    "JobNotFoundError",
    "JobNotReadyError",
    "JobStore",
    "JobStatusResponse",
    "RepositoryPathNotAllowedError",
    "ScanRequest",
    "build_error_payload",
    "parse_allowed_roots",
    "register_exception_handlers",
    "router",
]
