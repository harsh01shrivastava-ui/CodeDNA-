"""Orchestration service connecting CodeDNA Modules 1–5 without duplicating logic."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import time
from typing import Any

from app.analyzer import analyze_python_files
from app.debt import SUPPORTED_PYTHON_EXTENSIONS, analyze_technical_debt_files
from app.evolution import analyze_git_evolution
from app.graph import map_repository_dependencies
from app.scanner import ScanResult, scan_repository

from .errors import LocalPathsUnsupportedError, RepositoryPathNotAllowedError
from .github_archive import downloaded_github_archive, fetch_github_evolution
from .github_source import (
    GitHubRepoSpec,
    cloned_github_repository,
    is_remote_url_input,
    validate_github_url,
)
from .runtime import is_serverless_mode, should_use_github_archive
from .schemas import (
    AnalysisRequest,
    AnalysisSummary,
    ComplexityRequest,
    DebtRequest,
    DependencyRequest,
    EvolutionRequest,
    FullAnalysisResponse,
    ModuleName,
    ScanRequest,
)

ALLOWED_ROOTS_ENV_VAR = "CODEDNA_ALLOWED_ROOTS"

StageCallback = Callable[[str], None]


def parse_allowed_roots(raw_value: str | None = None) -> tuple[Path, ...]:
    """Parse ``CODEDNA_ALLOWED_ROOTS`` (separated by ``os.pathsep``) into resolved paths."""
    if raw_value is None:
        raw_value = os.getenv(ALLOWED_ROOTS_ENV_VAR, "")
    roots: list[Path] = []
    for entry in raw_value.split(os.pathsep):
        stripped = entry.strip()
        if stripped:
            roots.append(Path(stripped).expanduser().resolve())
    return tuple(roots)


def _to_relative_posix(raw_path: str, root: Path) -> str:
    """Convert an absolute path under ``root`` to a repository-relative POSIX path."""
    path = Path(raw_path)
    try:
        return path.resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        return path.as_posix()


def _normalize_complexity_payload(
    payload: dict[str, Any],
    root: Path,
    include_file_details: bool,
) -> dict[str, Any]:
    for key in ("complex_functions", "long_functions"):
        for item in payload.get(key, []):
            if "file_path" in item:
                item["file_path"] = _to_relative_posix(item["file_path"], root)

    files = payload.get("files", [])
    for file_item in files:
        if "file_path" in file_item:
            file_item["file_path"] = _to_relative_posix(file_item["file_path"], root)

    if not include_file_details:
        payload.pop("files", None)
    return payload


def _normalize_debt_payload(
    payload: dict[str, Any],
    root: Path,
    include_file_details: bool,
) -> dict[str, Any]:
    def normalize_findings(findings: list[dict[str, Any]]) -> None:
        for finding in findings:
            if "file_path" in finding:
                finding["file_path"] = _to_relative_posix(finding["file_path"], root)
            for location in finding.get("related_locations", []):
                if "file_path" in location:
                    location["file_path"] = _to_relative_posix(location["file_path"], root)

    normalize_findings(payload.get("findings", []))

    for file_item in payload.get("files", []):
        if "file_path" in file_item:
            file_item["file_path"] = _to_relative_posix(file_item["file_path"], root)
        normalize_findings(file_item.get("findings", []))

    if not include_file_details:
        payload.pop("files", None)
    return payload


def _trim_scan_payload(
    payload: dict[str, Any],
    include_file_details: bool,
) -> dict[str, Any]:
    if not include_file_details:
        payload.pop("files", None)
        payload.pop("folders", None)
    return payload


def _trim_dependency_payload(
    payload: dict[str, Any],
    include_file_details: bool,
) -> dict[str, Any]:
    if not include_file_details:
        payload.pop("files", None)
    return payload


def _select_python_files(scan_result: ScanResult) -> list[Path]:
    """Return full paths for Python source files discovered by Module 1."""
    root = scan_result.repository_path
    return [
        root / file_info.relative_path
        for file_info in scan_result.files
        if Path(file_info.relative_path).suffix.lower() in SUPPORTED_PYTHON_EXTENSIONS
    ]


class AnalysisOrchestrator:
    """Coordinates Repository Scanner, Complexity, Dependency, Evolution, and Debt modules."""

    def __init__(self, allowed_roots: Iterable[str | Path] | None = None) -> None:
        if allowed_roots is None:
            self._allowed_roots: tuple[Path, ...] = parse_allowed_roots()
        else:
            self._allowed_roots = tuple(
                Path(entry).expanduser().resolve() for entry in allowed_roots
            )

    def _enforce_allowed_roots(self, repository_path: str | Path) -> Path:
        """Validate ``repository_path`` against optional ``CODEDNA_ALLOWED_ROOTS``."""
        resolved = Path(repository_path).expanduser().resolve()
        if not self._allowed_roots:
            return resolved

        for allowed_root in self._allowed_roots:
            if resolved.is_relative_to(allowed_root):
                return resolved

        raise RepositoryPathNotAllowedError(
            f"Repository path '{resolved}' is outside allowed roots."
        )

    @contextmanager
    def _open_repository_source(
        self,
        repository_input: str,
        on_stage: StageCallback | None = None,
        *,
        need_files: bool = True,
    ) -> Iterator[tuple[Path | None, str, GitHubRepoSpec | None, float | None]]:
        """Yield ``(local_root, display_path, github_spec, deadline)`` for local or GitHub inputs.

        - Local paths enforce ``CODEDNA_ALLOWED_ROOTS`` and are rejected on serverless runtimes.
        - Public GitHub HTTPS URLs use full ``git clone`` locally when ``git`` is available,
          or safe tarball download + GitHub REST API fallback on serverless / git-less runtimes.
        """
        if is_remote_url_input(repository_input):
            if should_use_github_archive():
                spec = validate_github_url(repository_input)
                if not need_files:
                    yield None, spec.display_url, spec, None
                    return
                if on_stage is not None:
                    on_stage("cloning")
                with downloaded_github_archive(repository_input) as (
                    archive_spec,
                    extract_path,
                    deadline,
                ):
                    yield extract_path, archive_spec.display_url, archive_spec, deadline
                return

            if on_stage is not None:
                on_stage("cloning")
            with cloned_github_repository(repository_input) as (spec, clone_path):
                yield clone_path, spec.display_url, None, None
            return

        if is_serverless_mode():
            raise LocalPathsUnsupportedError(
                "Local filesystem paths are not supported in serverless deployment mode. "
                "Please provide a public HTTPS GitHub repository URL "
                "(e.g. https://github.com/owner/repository)."
            )

        resolved = self._enforce_allowed_roots(repository_input)
        yield resolved, str(resolved), None, None

    def run_scan(self, request: ScanRequest) -> dict[str, Any]:
        """Run Module 1 (Repository Scanner) only."""
        with self._open_repository_source(request.repository_path) as (
            local_root,
            display_path,
            _archive_spec,
            _deadline,
        ):
            assert local_root is not None
            scan_result = scan_repository(
                local_root, ignored_dirs=request.ignored_dirs
            )
            payload = scan_result.to_dict()
            payload["repository_path"] = display_path
            return payload

    def run_complexity(self, request: ComplexityRequest) -> dict[str, Any]:
        """Run Module 1 discovery followed by Module 2 (Complexity Analyzer)."""
        with self._open_repository_source(request.repository_path) as (
            local_root,
            _display_path,
            _archive_spec,
            _deadline,
        ):
            assert local_root is not None
            scan_result = scan_repository(
                local_root, ignored_dirs=request.ignored_dirs
            )
            py_files = _select_python_files(scan_result)
            report = analyze_python_files(
                py_files,
                complexity_threshold=request.options.complexity_threshold,
                long_function_threshold=request.options.long_function_threshold,
            )
            return _normalize_complexity_payload(
                report.to_dict(),
                scan_result.repository_path,
                include_file_details=request.include_file_details,
            )

    def run_dependencies(self, request: DependencyRequest) -> dict[str, Any]:
        """Run Module 1 discovery followed by Module 3 (Dependency Mapper)."""
        with self._open_repository_source(request.repository_path) as (
            local_root,
            display_path,
            _archive_spec,
            _deadline,
        ):
            assert local_root is not None
            scan_result = scan_repository(
                local_root, ignored_dirs=request.ignored_dirs
            )
            py_files = _select_python_files(scan_result)
            report = map_repository_dependencies(
                scan_result.repository_path,
                py_files,
                high_connectivity_threshold=request.options.high_connectivity_threshold,
            )
            payload = _trim_dependency_payload(
                report.to_dict(),
                include_file_details=request.include_file_details,
            )
            payload["repository_root"] = display_path
            return payload

    def run_evolution(self, request: EvolutionRequest) -> dict[str, Any]:
        """Run Module 4 (Git Evolution Analyzer) or GitHub REST API fallback."""
        with self._open_repository_source(
            request.repository_path, need_files=False
        ) as (local_root, display_path, archive_spec, deadline):
            if archive_spec is not None:
                return fetch_github_evolution(
                    archive_spec,
                    rev=request.options.rev,
                    top_n_files=request.options.top_n_files,
                    hotspot_min_commits=request.options.hotspot_min_commits,
                    hotspot_frequency_threshold=request.options.hotspot_frequency_threshold,
                    hotspot_std_multiplier=request.options.hotspot_std_multiplier,
                    max_commits=request.options.max_commits,
                    deadline=deadline,
                )
            assert local_root is not None
            report = analyze_git_evolution(
                local_root,
                rev=request.options.rev,
                top_n_files=request.options.top_n_files,
                hotspot_min_commits=request.options.hotspot_min_commits,
                hotspot_frequency_threshold=request.options.hotspot_frequency_threshold,
                hotspot_std_multiplier=request.options.hotspot_std_multiplier,
                max_commits=request.options.max_commits,
            )
            payload = report.to_dict()
            payload["repository_path"] = display_path
            return payload

    def run_debt(self, request: DebtRequest) -> dict[str, Any]:
        """Run Module 1 discovery followed by Module 5 (Technical Debt Analyzer)."""
        with self._open_repository_source(request.repository_path) as (
            local_root,
            _display_path,
            _archive_spec,
            _deadline,
        ):
            assert local_root is not None
            scan_result = scan_repository(
                local_root, ignored_dirs=request.ignored_dirs
            )
            py_files = _select_python_files(scan_result)
            report = analyze_technical_debt_files(
                py_files,
                thresholds=request.options.to_debt_thresholds(),
            )
            return _normalize_debt_payload(
                report.to_dict(),
                scan_result.repository_path,
                include_file_details=request.include_file_details,
            )

    def run_analysis(
        self,
        request: AnalysisRequest,
        on_stage: StageCallback | None = None,
    ) -> FullAnalysisResponse:
        """Run the requested subset (or all) of CodeDNA's five modules."""
        started = time.perf_counter()
        requested: set[ModuleName] = set(request.include_modules)
        modules_needing_scan = {"scan", "complexity", "dependencies", "debt"}
        need_files = bool(requested & modules_needing_scan)

        with self._open_repository_source(
            request.repository_path, on_stage=on_stage, need_files=need_files
        ) as (local_root, display_path, archive_spec, deadline):
            resolved = local_root
            scan_payload: dict[str, Any] | None = None
            complexity_payload: dict[str, Any] | None = None
            dependency_payload: dict[str, Any] | None = None
            evolution_payload: dict[str, Any] | None = None
            debt_payload: dict[str, Any] | None = None

            scan_result: ScanResult | None = None
            py_files: list[Path] = []

            if need_files:
                assert resolved is not None
                if on_stage is not None:
                    on_stage("scanning")
                scan_result = scan_repository(
                    resolved, ignored_dirs=request.ignored_dirs
                )
                resolved = scan_result.repository_path
                py_files = _select_python_files(scan_result)
                if "scan" in requested:
                    scan_payload = _trim_scan_payload(
                        scan_result.to_dict(),
                        include_file_details=request.include_file_details,
                    )
                    scan_payload["repository_path"] = display_path

            if "complexity" in requested:
                assert resolved is not None
                if on_stage is not None:
                    on_stage("complexity")
                complexity_report = analyze_python_files(
                    py_files,
                    complexity_threshold=request.complexity.complexity_threshold,
                    long_function_threshold=request.complexity.long_function_threshold,
                )
                complexity_payload = _normalize_complexity_payload(
                    complexity_report.to_dict(),
                    resolved,
                    include_file_details=request.include_file_details,
                )

            if "dependencies" in requested:
                assert resolved is not None
                if on_stage is not None:
                    on_stage("dependencies")
                dependency_report = map_repository_dependencies(
                    resolved,
                    py_files,
                    high_connectivity_threshold=request.dependencies.high_connectivity_threshold,
                )
                dependency_payload = _trim_dependency_payload(
                    dependency_report.to_dict(),
                    include_file_details=request.include_file_details,
                )
                dependency_payload["repository_root"] = display_path

            if "evolution" in requested:
                if on_stage is not None:
                    on_stage("evolution")
                if archive_spec is not None:
                    evolution_payload = fetch_github_evolution(
                        archive_spec,
                        rev=request.evolution.rev,
                        top_n_files=request.evolution.top_n_files,
                        hotspot_min_commits=request.evolution.hotspot_min_commits,
                        hotspot_frequency_threshold=request.evolution.hotspot_frequency_threshold,
                        hotspot_std_multiplier=request.evolution.hotspot_std_multiplier,
                        max_commits=request.evolution.max_commits,
                        deadline=deadline,
                    )
                else:
                    assert resolved is not None
                    evolution_report = analyze_git_evolution(
                        resolved,
                        rev=request.evolution.rev,
                        top_n_files=request.evolution.top_n_files,
                        hotspot_min_commits=request.evolution.hotspot_min_commits,
                        hotspot_frequency_threshold=request.evolution.hotspot_frequency_threshold,
                        hotspot_std_multiplier=request.evolution.hotspot_std_multiplier,
                        max_commits=request.evolution.max_commits,
                    )
                    evolution_payload = evolution_report.to_dict()
                    evolution_payload["repository_path"] = display_path

            if "debt" in requested:
                assert resolved is not None
                if on_stage is not None:
                    on_stage("debt")
                debt_report = analyze_technical_debt_files(
                    py_files,
                    thresholds=request.debt.to_debt_thresholds(),
                )
                debt_payload = _normalize_debt_payload(
                    debt_report.to_dict(),
                    resolved,
                    include_file_details=request.include_file_details,
                )

            summary = _build_summary(
                scan_result=scan_result,
                python_file_count=len(py_files) if scan_result is not None else None,
                complexity_payload=complexity_payload,
                dependency_payload=dependency_payload,
                evolution_payload=evolution_payload,
                debt_payload=debt_payload,
            )

            duration_ms = int((time.perf_counter() - started) * 1000)

            return FullAnalysisResponse(
                repository_path=display_path,
                generated_at=datetime.now(timezone.utc).isoformat(),
                duration_ms=duration_ms,
                modules_executed=list(request.include_modules),
                summary=summary,
                scan=scan_payload,
                complexity=complexity_payload,
                dependencies=dependency_payload,
                evolution=evolution_payload,
                debt=debt_payload,
            )


def _build_summary(
    *,
    scan_result: ScanResult | None,
    python_file_count: int | None,
    complexity_payload: dict[str, Any] | None,
    dependency_payload: dict[str, Any] | None,
    evolution_payload: dict[str, Any] | None,
    debt_payload: dict[str, Any] | None,
) -> AnalysisSummary:
    code_lines: int | None = None
    if complexity_payload is not None:
        code_lines = complexity_payload["line_metrics"]["code_lines"]
    elif debt_payload is not None:
        code_lines = debt_payload["line_metrics"]["code_lines"]

    return AnalysisSummary(
        total_files=scan_result.total_files if scan_result is not None else None,
        total_folders=scan_result.total_folders if scan_result is not None else None,
        python_files=python_file_count,
        code_lines=code_lines,
        total_functions=(
            complexity_payload["total_functions"] if complexity_payload is not None else None
        ),
        total_methods=(
            complexity_payload["total_methods"] if complexity_payload is not None else None
        ),
        total_classes=(
            complexity_payload["total_classes"] if complexity_payload is not None else None
        ),
        dependency_edges=(
            dependency_payload["graph"]["edge_count"]
            if dependency_payload is not None
            else None
        ),
        circular_dependencies=(
            len(dependency_payload["circular_dependencies"])
            if dependency_payload is not None
            else None
        ),
        total_commits=(
            evolution_payload["total_commits"] if evolution_payload is not None else None
        ),
        git_status=(
            evolution_payload["status"] if evolution_payload is not None else None
        ),
        hotspots=(
            len(evolution_payload["hotspots"]) if evolution_payload is not None else None
        ),
        debt_score=(
            debt_payload["debt_score"]["score"] if debt_payload is not None else None
        ),
        debt_grade=(
            debt_payload["debt_score"]["grade"] if debt_payload is not None else None
        ),
        total_debt_findings=(
            debt_payload["total_findings"] if debt_payload is not None else None
        ),
    )
