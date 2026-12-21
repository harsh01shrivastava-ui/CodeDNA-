"""Pydantic v2 request and response schemas for the CodeDNA FastAPI backend."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.analyzer import DEFAULT_COMPLEXITY_THRESHOLD, DEFAULT_LONG_FUNCTION_THRESHOLD
from app.debt import DebtThresholds
from app.evolution import (
    DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
    DEFAULT_HOTSPOT_MIN_COMMITS,
    DEFAULT_HOTSPOT_STD_MULTIPLIER,
    DEFAULT_TOP_N_FILES,
)
from app.graph import DEFAULT_HIGH_CONNECTIVITY_THRESHOLD
from app.scanner import DEFAULT_IGNORED_DIRS

ModuleName = Literal["scan", "complexity", "dependencies", "evolution", "debt"]
JobState = Literal["queued", "running", "completed", "failed"]

ALL_MODULES: tuple[ModuleName, ...] = (
    "scan",
    "complexity",
    "dependencies",
    "evolution",
    "debt",
)

_DEFAULT_DEBT_THRESHOLDS = DebtThresholds()


class ErrorDetail(BaseModel):
    """Standardized error payload returned by all API error responses."""

    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorDetail


class RuntimeFeatures(BaseModel):
    """Capabilities supported by the current backend runtime environment."""

    background_jobs: bool = True
    local_paths: bool = True
    git_clone_mode: Literal["full_git", "github_api"] = "full_git"


class HealthResponse(BaseModel):
    """Response schema for the liveness health endpoint."""

    status: Literal["ok"] = "ok"
    service: str = "CodeDNA API"
    version: str = "1.0.0"
    features: RuntimeFeatures | None = None


class ComplexityOptions(BaseModel):
    """Configurable thresholds for Module 2 (Complexity Analyzer)."""

    model_config = ConfigDict(extra="forbid")

    complexity_threshold: int = Field(default=DEFAULT_COMPLEXITY_THRESHOLD, ge=1)
    long_function_threshold: int = Field(default=DEFAULT_LONG_FUNCTION_THRESHOLD, ge=1)


class DependencyOptions(BaseModel):
    """Configurable options for Module 3 (Dependency Mapper)."""

    model_config = ConfigDict(extra="forbid")

    high_connectivity_threshold: int = Field(
        default=DEFAULT_HIGH_CONNECTIVITY_THRESHOLD, ge=1
    )


class EvolutionOptions(BaseModel):
    """Configurable options for Module 4 (Git Evolution Analyzer)."""

    model_config = ConfigDict(extra="forbid")

    rev: str = Field(default="HEAD", min_length=1)
    top_n_files: int = Field(default=DEFAULT_TOP_N_FILES, ge=1)
    hotspot_min_commits: int = Field(default=DEFAULT_HOTSPOT_MIN_COMMITS, ge=1)
    hotspot_frequency_threshold: float = Field(
        default=DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD, gt=0.0, le=1.0
    )
    hotspot_std_multiplier: float = Field(default=DEFAULT_HOTSPOT_STD_MULTIPLIER, ge=0.0)
    max_commits: int | None = Field(default=None, ge=1)

    @field_validator("rev")
    @classmethod
    def validate_rev(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("rev must not be empty.")
        return stripped


class DebtOptions(BaseModel):
    """Configurable thresholds for Module 5 (Technical Debt Analyzer)."""

    model_config = ConfigDict(extra="forbid")

    complexity_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.complexity_threshold, ge=1
    )
    high_complexity_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.high_complexity_threshold, ge=1
    )
    critical_complexity_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.critical_complexity_threshold, ge=1
    )
    long_function_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.long_function_threshold, ge=1
    )
    very_long_function_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.very_long_function_threshold, ge=1
    )
    large_class_line_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.large_class_line_threshold, ge=1
    )
    very_large_class_line_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.very_large_class_line_threshold, ge=1
    )
    large_class_method_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.large_class_method_threshold, ge=1
    )
    very_large_class_method_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.very_large_class_method_threshold, ge=1
    )
    large_file_line_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.large_file_line_threshold, ge=1
    )
    very_large_file_line_threshold: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.very_large_file_line_threshold, ge=1
    )
    duplicate_block_min_lines: int = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.duplicate_block_min_lines, ge=1
    )
    near_duplicate_similarity_threshold: float = Field(
        default=_DEFAULT_DEBT_THRESHOLDS.near_duplicate_similarity_threshold,
        gt=0.0,
        le=1.0,
    )

    @model_validator(mode="after")
    def validate_with_debt_thresholds(self) -> DebtOptions:
        # Reuse DebtThresholds validation directly instead of duplicating ordering rules.
        self.to_debt_thresholds()
        return self

    def to_debt_thresholds(self) -> DebtThresholds:
        """Convert validated API options into a :class:`DebtThresholds` instance."""
        return DebtThresholds(
            complexity_threshold=self.complexity_threshold,
            high_complexity_threshold=self.high_complexity_threshold,
            critical_complexity_threshold=self.critical_complexity_threshold,
            long_function_threshold=self.long_function_threshold,
            very_long_function_threshold=self.very_long_function_threshold,
            large_class_line_threshold=self.large_class_line_threshold,
            very_large_class_line_threshold=self.very_large_class_line_threshold,
            large_class_method_threshold=self.large_class_method_threshold,
            very_large_class_method_threshold=self.very_large_class_method_threshold,
            large_file_line_threshold=self.large_file_line_threshold,
            very_large_file_line_threshold=self.very_large_file_line_threshold,
            duplicate_block_min_lines=self.duplicate_block_min_lines,
            near_duplicate_similarity_threshold=self.near_duplicate_similarity_threshold,
        )


class BaseRepositoryRequest(BaseModel):
    """Base request model accepting a local repository path and ignore rules."""

    model_config = ConfigDict(extra="forbid")

    repository_path: str = Field(..., min_length=1)
    ignored_dirs: list[str] | None = Field(
        default=None,
        description=(
            "Optional override list of directory names to ignore. "
            f"Defaults to {sorted(DEFAULT_IGNORED_DIRS)}."
        ),
    )

    @field_validator("repository_path")
    @classmethod
    def validate_repository_path(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("repository_path must not be empty or whitespace.")
        return stripped

    @field_validator("ignored_dirs")
    @classmethod
    def validate_ignored_dirs(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for entry in value:
            stripped = entry.strip()
            if not stripped:
                raise ValueError("ignored_dirs entries must not be empty.")
            cleaned.append(stripped)
        return cleaned


class ScanRequest(BaseRepositoryRequest):
    """Request schema for Module 1 (Repository Scanner) endpoint."""


class ComplexityRequest(BaseRepositoryRequest):
    """Request schema for Module 2 (Complexity Analyzer) endpoint."""

    options: ComplexityOptions = Field(default_factory=ComplexityOptions)
    include_file_details: bool = True


class DependencyRequest(BaseRepositoryRequest):
    """Request schema for Module 3 (Dependency Mapper) endpoint."""

    options: DependencyOptions = Field(default_factory=DependencyOptions)
    include_file_details: bool = True


class EvolutionRequest(BaseModel):
    """Request schema for Module 4 (Git Evolution Analyzer) endpoint."""

    model_config = ConfigDict(extra="forbid")

    repository_path: str = Field(..., min_length=1)
    options: EvolutionOptions = Field(default_factory=EvolutionOptions)

    @field_validator("repository_path")
    @classmethod
    def validate_repository_path(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("repository_path must not be empty or whitespace.")
        return stripped


class DebtRequest(BaseRepositoryRequest):
    """Request schema for Module 5 (Technical Debt Analyzer) endpoint."""

    options: DebtOptions = Field(default_factory=DebtOptions)
    include_file_details: bool = True


class AnalysisRequest(BaseRepositoryRequest):
    """Request schema for unified full or partial repository analysis."""

    include_modules: list[ModuleName] = Field(
        default_factory=lambda: list(ALL_MODULES)
    )
    include_file_details: bool = True
    complexity: ComplexityOptions = Field(default_factory=ComplexityOptions)
    dependencies: DependencyOptions = Field(default_factory=DependencyOptions)
    evolution: EvolutionOptions = Field(default_factory=EvolutionOptions)
    debt: DebtOptions = Field(default_factory=DebtOptions)

    @field_validator("include_modules")
    @classmethod
    def validate_include_modules(cls, value: list[ModuleName]) -> list[ModuleName]:
        if not value:
            raise ValueError("include_modules must contain at least one module name.")
        deduped: list[ModuleName] = []
        for module in value:
            if module not in deduped:
                deduped.append(module)
        return deduped


class AnalysisSummary(BaseModel):
    """Compact KPI summary designed for dashboard overview cards."""

    total_files: int | None = None
    total_folders: int | None = None
    python_files: int | None = None
    code_lines: int | None = None
    total_functions: int | None = None
    total_methods: int | None = None
    total_classes: int | None = None
    dependency_edges: int | None = None
    circular_dependencies: int | None = None
    total_commits: int | None = None
    git_status: str | None = None
    hotspots: int | None = None
    debt_score: float | None = None
    debt_grade: str | None = None
    total_debt_findings: int | None = None


class FullAnalysisResponse(BaseModel):
    """Unified response envelope returned by ``POST /api/v1/analyze`` and job results."""

    schema_version: str = "1.0"
    repository_path: str
    generated_at: str
    duration_ms: int
    modules_executed: list[ModuleName]
    summary: AnalysisSummary
    scan: dict[str, Any] | None = None
    complexity: dict[str, Any] | None = None
    dependencies: dict[str, Any] | None = None
    evolution: dict[str, Any] | None = None
    debt: dict[str, Any] | None = None


class JobStatusResponse(BaseModel):
    """Status and progress metadata for a background analysis job."""

    job_id: str
    status: JobState
    stage: str | None = None
    repository_path: str
    modules_requested: list[ModuleName]
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: int | None = None
    error: ErrorDetail | None = None
