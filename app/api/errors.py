"""API-layer exceptions and FastAPI exception handler registration."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.scanner import (
    InvalidRepositoryPathError,
    RepositoryPermissionError,
    RepositoryScanError,
)

from .github_source import GitHubCloneError, InvalidGitHubUrlError


class RepositoryPathNotAllowedError(Exception):
    """Raised when a requested path is outside ``CODEDNA_ALLOWED_ROOTS``."""


class JobNotFoundError(Exception):
    """Raised when a requested background analysis job ID does not exist."""


class JobNotReadyError(Exception):
    """Raised when a job's result is requested before it has completed."""


class LocalPathsUnsupportedError(Exception):
    """Raised when a local filesystem path is submitted on a serverless runtime."""


class BackgroundJobsUnavailableError(Exception):
    """Raised when background job endpoints are called on a serverless runtime."""


def build_error_payload(
    code: str,
    message: str,
    details: Any = None,
) -> dict[str, dict[str, Any]]:
    """Build a consistent JSON error envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
        }
    }


def _json_error(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=build_error_payload(code=code, message=message, details=details),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized JSON error handlers to a FastAPI application."""

    @app.exception_handler(RepositoryPathNotAllowedError)
    async def handle_path_not_allowed(
        _request: Request,
        exc: RepositoryPathNotAllowedError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_403_FORBIDDEN,
            "REPOSITORY_PATH_NOT_ALLOWED",
            str(exc),
        )

    @app.exception_handler(RepositoryPermissionError)
    async def handle_permission_error(
        _request: Request,
        exc: RepositoryPermissionError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_403_FORBIDDEN,
            "REPOSITORY_PERMISSION_DENIED",
            str(exc),
        )

    @app.exception_handler(InvalidRepositoryPathError)
    async def handle_invalid_repo_path(
        _request: Request,
        exc: InvalidRepositoryPathError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_REPOSITORY_PATH",
            str(exc),
        )

    @app.exception_handler(InvalidGitHubUrlError)
    async def handle_invalid_github_url(
        _request: Request,
        exc: InvalidGitHubUrlError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_GITHUB_URL",
            str(exc),
        )

    @app.exception_handler(GitHubCloneError)
    async def handle_github_clone_error(
        _request: Request,
        exc: GitHubCloneError,
    ) -> JSONResponse:
        return _json_error(
            exc.status_code,
            exc.code,
            str(exc),
        )

    @app.exception_handler(RepositoryScanError)
    async def handle_scan_error(
        _request: Request,
        exc: RepositoryScanError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "REPOSITORY_SCAN_ERROR",
            str(exc),
        )

    @app.exception_handler(JobNotFoundError)
    async def handle_job_not_found(
        _request: Request,
        exc: JobNotFoundError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "JOB_NOT_FOUND",
            str(exc),
        )

    @app.exception_handler(JobNotReadyError)
    async def handle_job_not_ready(
        _request: Request,
        exc: JobNotReadyError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_409_CONFLICT,
            "JOB_NOT_READY",
            str(exc),
        )

    @app.exception_handler(LocalPathsUnsupportedError)
    async def handle_local_paths_unsupported(
        _request: Request,
        exc: LocalPathsUnsupportedError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_400_BAD_REQUEST,
            "LOCAL_PATHS_UNSUPPORTED_ON_SERVERLESS",
            str(exc),
        )

    @app.exception_handler(BackgroundJobsUnavailableError)
    async def handle_jobs_unavailable(
        _request: Request,
        exc: BackgroundJobsUnavailableError,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_501_NOT_IMPLEMENTED,
            "JOB_MODE_UNAVAILABLE_SERVERLESS",
            str(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
            for err in exc.errors()
        ]
        return _json_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Request validation failed.",
            details=sanitized_errors,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(
        _request: Request,
        exc: HTTPException,
    ) -> JSONResponse:
        return _json_error(
            exc.status_code,
            "HTTP_ERROR",
            str(exc.detail),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request,
        _exc: Exception,
    ) -> JSONResponse:
        return _json_error(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal error occurred.",
        )
