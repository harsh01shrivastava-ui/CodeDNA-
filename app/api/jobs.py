"""Thread-safe in-memory background job store for long-running repository analyses."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
import time
from uuid import uuid4

from app.scanner import (
    InvalidRepositoryPathError,
    RepositoryPermissionError,
    RepositoryScanError,
)

from .errors import (
    JobNotFoundError,
    JobNotReadyError,
    RepositoryPathNotAllowedError,
)
from .github_source import GitHubCloneError, InvalidGitHubUrlError
from .schemas import (
    AnalysisRequest,
    ErrorDetail,
    FullAnalysisResponse,
    JobState,
    JobStatusResponse,
    ModuleName,
)
from .service import AnalysisOrchestrator

DEFAULT_MAX_WORKERS = 2
DEFAULT_MAX_JOBS = 50


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _exception_to_error_detail(exc: Exception) -> ErrorDetail:
    if isinstance(exc, RepositoryPathNotAllowedError):
        return ErrorDetail(code="REPOSITORY_PATH_NOT_ALLOWED", message=str(exc))
    if isinstance(exc, RepositoryPermissionError):
        return ErrorDetail(code="REPOSITORY_PERMISSION_DENIED", message=str(exc))
    if isinstance(exc, InvalidRepositoryPathError):
        return ErrorDetail(code="INVALID_REPOSITORY_PATH", message=str(exc))
    if isinstance(exc, InvalidGitHubUrlError):
        return ErrorDetail(code="INVALID_GITHUB_URL", message=str(exc))
    if isinstance(exc, GitHubCloneError):
        return ErrorDetail(code=exc.code, message=str(exc))
    if isinstance(exc, RepositoryScanError):
        return ErrorDetail(code="REPOSITORY_SCAN_ERROR", message=str(exc))
    return ErrorDetail(
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred during background analysis.",
    )


@dataclass
class _JobRecord:
    job_id: str
    repository_path: str
    modules_requested: list[ModuleName]
    created_at: str
    status: JobState = "queued"
    stage: str | None = "queued"
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: int | None = None
    error: ErrorDetail | None = None
    result: FullAnalysisResponse | None = field(default=None, repr=False)

    def to_status_response(self) -> JobStatusResponse:
        return JobStatusResponse(
            job_id=self.job_id,
            status=self.status,
            stage=self.stage,
            repository_path=self.repository_path,
            modules_requested=list(self.modules_requested),
            created_at=self.created_at,
            started_at=self.started_at,
            completed_at=self.completed_at,
            duration_ms=self.duration_ms,
            error=self.error,
        )


class JobStore:
    """In-memory background analysis runner with bounded history retention.

    Note:
        Job state is local to a single Python process and is cleared on restart.
        This class is isolated behind a narrow interface so SQLite/Redis can
        replace it later without modifying API routes.
    """

    def __init__(
        self,
        orchestrator: AnalysisOrchestrator,
        max_workers: int = DEFAULT_MAX_WORKERS,
        max_jobs: int = DEFAULT_MAX_JOBS,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1.")
        if max_jobs < 1:
            raise ValueError("max_jobs must be >= 1.")

        self._orchestrator = orchestrator
        self._max_jobs = max_jobs
        self._lock = threading.Lock()
        self._jobs: OrderedDict[str, _JobRecord] = OrderedDict()
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="codedna-job",
        )

    def submit(self, request: AnalysisRequest) -> JobStatusResponse:
        """Enqueue a repository analysis job and return its initial status."""
        job_id = uuid4().hex
        record = _JobRecord(
            job_id=job_id,
            repository_path=request.repository_path,
            modules_requested=list(request.include_modules),
            created_at=_utc_now_iso(),
        )

        with self._lock:
            self._evict_if_needed()
            self._jobs[job_id] = record
            snapshot = record.to_status_response()

        self._executor.submit(self._run_job, job_id, request)
        return snapshot

    def _evict_if_needed(self) -> None:
        while len(self._jobs) >= self._max_jobs:
            evict_key = next(
                (
                    key
                    for key, rec in self._jobs.items()
                    if rec.status in {"completed", "failed"}
                ),
                None,
            )
            if evict_key is None:
                break
            del self._jobs[evict_key]

    def _update_stage(self, job_id: str, stage: str) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is not None and record.status == "running":
                record.stage = stage

    def _run_job(self, job_id: str, request: AnalysisRequest) -> None:
        started_perf = time.perf_counter()
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return
            record.status = "running"
            record.stage = "starting"
            record.started_at = _utc_now_iso()

        try:
            response = self._orchestrator.run_analysis(
                request,
                on_stage=lambda stage: self._update_stage(job_id, stage),
            )
        except Exception as exc:
            duration_ms = int((time.perf_counter() - started_perf) * 1000)
            with self._lock:
                record = self._jobs.get(job_id)
                if record is not None:
                    record.status = "failed"
                    record.stage = "failed"
                    record.completed_at = _utc_now_iso()
                    record.duration_ms = duration_ms
                    record.error = _exception_to_error_detail(exc)
            return

        duration_ms = int((time.perf_counter() - started_perf) * 1000)
        with self._lock:
            record = self._jobs.get(job_id)
            if record is not None:
                record.status = "completed"
                record.stage = "completed"
                record.completed_at = _utc_now_iso()
                record.duration_ms = duration_ms
                record.repository_path = response.repository_path
                record.result = response

    def get_status(self, job_id: str) -> JobStatusResponse:
        """Return the current status snapshot for ``job_id``."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' was not found.")
            return record.to_status_response()

    def get_result(self, job_id: str) -> FullAnalysisResponse:
        """Return the completed analysis result for ``job_id``."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' was not found.")
            if record.status in {"queued", "running"}:
                raise JobNotReadyError(
                    f"Job '{job_id}' is still {record.status}."
                )
            if record.status == "failed":
                message = (
                    record.error.message
                    if record.error is not None
                    else "Analysis job failed."
                )
                raise JobNotReadyError(f"Job '{job_id}' failed: {message}")
            assert record.result is not None
            return record.result

    def list_jobs(self, limit: int = 20) -> list[JobStatusResponse]:
        """Return most recent jobs (newest first), up to ``limit`` entries."""
        with self._lock:
            items = list(self._jobs.values())
            items.reverse()
            return [item.to_status_response() for item in items[:limit]]

    def shutdown(self, wait: bool = True) -> None:
        """Shut down the underlying worker executor."""
        self._executor.shutdown(wait=wait)
