"""Technical debt analyzer reusing CodeDNA's ComplexityAnalyzer and AST import extractor."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
import difflib
from pathlib import Path
import re
from typing import Any

from app.analyzer import ComplexityAnalyzer, FileAnalysisResult, LineMetrics
from app.graph import extract_imports

SUPPORTED_PYTHON_EXTENSIONS: frozenset[str] = frozenset({".py", ".pyi", ".pyw"})

SEVERITY_POINTS: dict[str, int] = {
    "low": 2,
    "medium": 5,
    "high": 12,
    "critical": 25,
}

KNOWN_LIMITATIONS: tuple[str, ...] = (
    "Unused import detection is heuristic: static analysis cannot detect side-effect imports, dynamic globals()/eval()/getattr() lookups, or external re-exports outside __init__.py and __all__.",
    "__init__.py files and try/except ImportError/ModuleNotFoundError blocks are skipped for unused import checks to avoid false positives.",
    "Exact duplicate detection compares normalized non-blank, non-comment lines; formatting-only changes across line breaks may escape exact matching.",
    "Near-duplicate detection compares normalized AST structure of functions/methods and may flag legitimately similar boilerplate code.",
    "Debt scores use heuristic severity weights normalized per 100 code lines and are intended for relative prioritization rather than absolute engineering cost.",
    "Only Python source files (.py, .pyi, .pyw) are currently supported; other file types are reported as unsupported.",
)

_IDENTIFIER_PATTERN = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


def _validate_positive_int(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}.")
    return value


def _validate_ratio(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number in (0, 1], got {value!r}.")
    numeric = float(value)
    if not (0.0 < numeric <= 1.0):
        raise ValueError(f"{name} must be in (0, 1], got {value!r}.")
    return numeric


@dataclass(frozen=True)
class DebtThresholds:
    """Configurable thresholds controlling technical debt detection."""

    complexity_threshold: int = 10
    high_complexity_threshold: int = 20
    critical_complexity_threshold: int = 30
    long_function_threshold: int = 50
    very_long_function_threshold: int = 100
    large_class_line_threshold: int = 300
    very_large_class_line_threshold: int = 600
    large_class_method_threshold: int = 15
    very_large_class_method_threshold: int = 25
    large_file_line_threshold: int = 500
    very_large_file_line_threshold: int = 1000
    duplicate_block_min_lines: int = 6
    near_duplicate_similarity_threshold: float = 0.85

    def __post_init__(self) -> None:
        _validate_positive_int("complexity_threshold", self.complexity_threshold)
        _validate_positive_int("high_complexity_threshold", self.high_complexity_threshold)
        _validate_positive_int(
            "critical_complexity_threshold", self.critical_complexity_threshold
        )
        _validate_positive_int("long_function_threshold", self.long_function_threshold)
        _validate_positive_int(
            "very_long_function_threshold", self.very_long_function_threshold
        )
        _validate_positive_int("large_class_line_threshold", self.large_class_line_threshold)
        _validate_positive_int(
            "very_large_class_line_threshold", self.very_large_class_line_threshold
        )
        _validate_positive_int(
            "large_class_method_threshold", self.large_class_method_threshold
        )
        _validate_positive_int(
            "very_large_class_method_threshold", self.very_large_class_method_threshold
        )
        _validate_positive_int("large_file_line_threshold", self.large_file_line_threshold)
        _validate_positive_int(
            "very_large_file_line_threshold", self.very_large_file_line_threshold
        )
        _validate_positive_int("duplicate_block_min_lines", self.duplicate_block_min_lines)
        _validate_ratio(
            "near_duplicate_similarity_threshold",
            self.near_duplicate_similarity_threshold,
        )

        if not (
            self.complexity_threshold
            <= self.high_complexity_threshold
            <= self.critical_complexity_threshold
        ):
            raise ValueError(
                "Complexity thresholds must satisfy "
                "complexity_threshold <= high_complexity_threshold <= critical_complexity_threshold."
            )
        if self.long_function_threshold > self.very_long_function_threshold:
            raise ValueError(
                "long_function_threshold must be <= very_long_function_threshold."
            )
        if self.large_class_line_threshold > self.very_large_class_line_threshold:
            raise ValueError(
                "large_class_line_threshold must be <= very_large_class_line_threshold."
            )
        if self.large_class_method_threshold > self.very_large_class_method_threshold:
            raise ValueError(
                "large_class_method_threshold must be <= very_large_class_method_threshold."
            )
        if self.large_file_line_threshold > self.very_large_file_line_threshold:
            raise ValueError(
                "large_file_line_threshold must be <= very_large_file_line_threshold."
            )

    def to_dict(self) -> dict[str, int | float]:
        """Convert thresholds to a JSON-serializable dictionary."""
        return {
            "complexity_threshold": self.complexity_threshold,
            "high_complexity_threshold": self.high_complexity_threshold,
            "critical_complexity_threshold": self.critical_complexity_threshold,
            "long_function_threshold": self.long_function_threshold,
            "very_long_function_threshold": self.very_long_function_threshold,
            "large_class_line_threshold": self.large_class_line_threshold,
            "very_large_class_line_threshold": self.very_large_class_line_threshold,
            "large_class_method_threshold": self.large_class_method_threshold,
            "very_large_class_method_threshold": self.very_large_class_method_threshold,
            "large_file_line_threshold": self.large_file_line_threshold,
            "very_large_file_line_threshold": self.very_large_file_line_threshold,
            "duplicate_block_min_lines": self.duplicate_block_min_lines,
            "near_duplicate_similarity_threshold": self.near_duplicate_similarity_threshold,
        }


@dataclass(frozen=True)
class DebtError:
    """Structured error information for unsupported or unreadable files."""

    type: str
    message: str
    line: int | None = None
    offset: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert error information to a JSON-serializable dictionary."""
        return {
            "type": self.type,
            "message": self.message,
            "line": self.line,
            "offset": self.offset,
        }


@dataclass(frozen=True)
class DebtFinding:
    """Single technical debt or maintainability finding."""

    finding_id: str
    category: str
    severity: str  # "low", "medium", "high", or "critical"
    confidence: str  # "high", "medium", or "heuristic"
    file_path: str
    symbol: str | None
    start_line: int | None
    end_line: int | None
    metric_value: int | float
    threshold: int | float
    points: int
    message: str
    recommendation: str
    related_locations: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert finding details to a JSON-serializable dictionary."""
        return {
            "finding_id": self.finding_id,
            "category": self.category,
            "severity": self.severity,
            "confidence": self.confidence,
            "file_path": self.file_path,
            "symbol": self.symbol,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "metric_value": self.metric_value,
            "threshold": self.threshold,
            "points": self.points,
            "message": self.message,
            "recommendation": self.recommendation,
            "related_locations": list(self.related_locations),
        }


@dataclass(frozen=True)
class DebtScore:
    """Explainable technical debt score on a 0–100 scale (0 = minimal debt)."""

    score: float
    grade: str
    rating: str
    raw_debt_points: int
    debt_density: float
    code_lines: int
    points_by_severity: dict[str, int]
    points_by_category: dict[str, int]
    formula: str

    def to_dict(self) -> dict[str, Any]:
        """Convert score breakdown to a JSON-serializable dictionary."""
        return {
            "score": self.score,
            "grade": self.grade,
            "rating": self.rating,
            "raw_debt_points": self.raw_debt_points,
            "debt_density": self.debt_density,
            "code_lines": self.code_lines,
            "points_by_severity": dict(self.points_by_severity),
            "points_by_category": dict(self.points_by_category),
            "formula": self.formula,
        }


@dataclass
class FileDebtResult:
    """Technical debt analysis result for a single file."""

    file_path: str
    status: str  # "ok", "syntax_error", "unsupported", or "error"
    line_metrics: LineMetrics
    debt_score: DebtScore
    findings: list[DebtFinding] = field(default_factory=list)
    error: DebtError | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert file debt result to a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "status": self.status,
            "line_metrics": self.line_metrics.to_dict(),
            "debt_score": self.debt_score.to_dict(),
            "finding_count": len(self.findings),
            "findings": [item.to_dict() for item in self.findings],
            "error": self.error.to_dict() if self.error is not None else None,
        }


@dataclass
class DebtReport:
    """Aggregated technical debt report across one or more files."""

    thresholds: DebtThresholds
    total_files: int
    analyzed_files: int
    unsupported_files: int
    error_files: int
    line_metrics: LineMetrics
    debt_score: DebtScore
    total_findings: int
    findings_by_severity: dict[str, int]
    findings_by_category: dict[str, int]
    findings: list[DebtFinding] = field(default_factory=list)
    files: list[FileDebtResult] = field(default_factory=list)
    limitations: list[str] = field(default_factory=lambda: list(KNOWN_LIMITATIONS))

    def to_dict(self) -> dict[str, Any]:
        """Convert full debt report to a JSON-serializable dictionary."""
        return {
            "thresholds": self.thresholds.to_dict(),
            "total_files": self.total_files,
            "analyzed_files": self.analyzed_files,
            "unsupported_files": self.unsupported_files,
            "error_files": self.error_files,
            "line_metrics": self.line_metrics.to_dict(),
            "debt_score": self.debt_score.to_dict(),
            "total_findings": self.total_findings,
            "findings_by_severity": dict(self.findings_by_severity),
            "findings_by_category": dict(self.findings_by_category),
            "findings": [item.to_dict() for item in self.findings],
            "files": [file_result.to_dict() for file_result in self.files],
            "limitations": list(self.limitations),
        }


def _score_to_grade(score: float) -> tuple[str, str]:
    if score <= 15.0:
        return "A", "Low"
    if score <= 35.0:
        return "B", "Moderate"
    if score <= 60.0:
        return "C", "Elevated"
    if score <= 80.0:
        return "D", "High"
    return "F", "Critical"


def calculate_debt_score(
    findings: Iterable[DebtFinding],
    code_lines: int,
) -> DebtScore:
    """Calculate an explainable 0–100 technical debt score from findings."""
    points_by_severity: dict[str, int] = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
    }
    points_by_category: dict[str, int] = defaultdict(int)
    raw_points = 0

    for finding in findings:
        raw_points += finding.points
        points_by_severity[finding.severity] = (
            points_by_severity.get(finding.severity, 0) + finding.points
        )
        points_by_category[finding.category] += finding.points

    effective_blocks = max(1.0, code_lines / 100.0)
    debt_density = round(raw_points / effective_blocks, 2)
    score = min(100.0, round(debt_density * 2.0, 2))
    grade, rating = _score_to_grade(score)

    return DebtScore(
        score=score,
        grade=grade,
        rating=rating,
        raw_debt_points=raw_points,
        debt_density=debt_density,
        code_lines=code_lines,
        points_by_severity=points_by_severity,
        points_by_category=dict(sorted(points_by_category.items())),
        formula=(
            "raw_points = sum(severity_weight); "
            "debt_density = raw_points / max(1, code_lines / 100); "
            "score = min(100, debt_density * 2)"
        ),
    )


def _collect_all_exports(tree: ast.Module) -> set[str]:
    """Collect string names explicitly listed in ``__all__``."""
    exports: set[str] = set()

    for node in tree.body:
        target_names: list[str] = []
        value: ast.AST | None = None

        if isinstance(node, ast.Assign):
            target_names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_names = [node.target.id]
            value = node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            target_names = [node.target.id]
            value = node.value

        if "__all__" in target_names and isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            for elt in value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    exports.add(elt.value)

    return exports


def _collect_string_annotation_identifiers(tree: ast.AST) -> set[str]:
    """Extract identifier tokens appearing inside quoted type annotations."""
    identifiers: set[str] = set()

    def scan_annotation(node: ast.AST | None) -> None:
        if node is None:
            return
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                identifiers.update(_IDENTIFIER_PATTERN.findall(sub.value))

    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            scan_annotation(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scan_annotation(node.returns)
        elif isinstance(node, ast.AnnAssign):
            scan_annotation(node.annotation)

    return identifiers


def _collect_import_guard_lines(tree: ast.AST) -> set[int]:
    """Collect line numbers of imports inside ``try`` blocks catching ImportError."""
    guarded_lines: set[int] = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        catches_import_error = False
        for handler in node.handlers:
            exc_type = handler.type
            if exc_type is None:
                continue
            names: list[str] = []
            if isinstance(exc_type, ast.Name):
                names.append(exc_type.id)
            elif isinstance(exc_type, ast.Tuple):
                names.extend(e.id for e in exc_type.elts if isinstance(e, ast.Name))
            if any(name in {"ImportError", "ModuleNotFoundError"} for name in names):
                catches_import_error = True
                break

        if catches_import_error:
            for stmt in node.body:
                for sub in ast.walk(stmt):
                    if isinstance(sub, (ast.Import, ast.ImportFrom)):
                        guarded_lines.add(sub.lineno)

    return guarded_lines


def _detect_unused_imports(tree: ast.Module, file_path: str) -> list[dict[str, Any]]:
    """Heuristically identify imports whose bound local names are never referenced."""
    if Path(file_path).name == "__init__.py":
        return []

    raw_imports = extract_imports(tree)
    if not raw_imports:
        return []

    used_names: set[str] = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    used_names.update(_collect_all_exports(tree))
    used_names.update(_collect_string_annotation_identifiers(tree))
    guarded_lines = _collect_import_guard_lines(tree)

    unused: list[dict[str, Any]] = []
    seen_bound: set[tuple[str, int]] = set()

    for raw_import in raw_imports:
        if raw_import.line in guarded_lines:
            continue
        if raw_import.statement_type == "from_import":
            if raw_import.module == "__future__":
                continue
            if raw_import.imported_name == "*":
                continue
            bound_name = raw_import.alias or raw_import.imported_name
        else:
            bound_name = raw_import.alias or raw_import.module.split(".", 1)[0]

        if not bound_name or bound_name == "_":
            continue

        key = (bound_name, raw_import.line)
        if key in seen_bound:
            continue

        if bound_name not in used_names:
            seen_bound.add(key)
            unused.append(
                {
                    "bound_name": bound_name,
                    "display_target": raw_import.display_target(),
                    "line": raw_import.line,
                }
            )

    return unused


def _normalize_source_lines(source: str) -> list[tuple[int, str]]:
    """Return ``(1-based line_number, normalized_text)`` for non-blank, non-comment lines."""
    normalized: list[tuple[int, str]] = []
    for line_no, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        collapsed = " ".join(stripped.split())
        normalized.append((line_no, collapsed))
    return normalized


def _detect_exact_duplicates(
    normalized_by_file: dict[str, list[tuple[int, str]]],
    min_lines: int,
) -> list[dict[str, Any]]:
    """Find exact normalized duplicate line blocks within or across files."""
    window_map: dict[tuple[str, ...], list[tuple[str, int]]] = defaultdict(list)

    for file_path in sorted(normalized_by_file):
        entries = normalized_by_file[file_path]
        if len(entries) < min_lines:
            continue
        texts = [text for _, text in entries]
        for idx in range(len(texts) - min_lines + 1):
            window = tuple(texts[idx : idx + min_lines])
            window_map[window].append((file_path, idx))

    covered: set[tuple[str, int]] = set()
    duplicates: list[dict[str, Any]] = []

    def is_covered(file_path: str, start_idx: int, length: int) -> bool:
        return any((file_path, idx) in covered for idx in range(start_idx, start_idx + length))

    def mark_covered(file_path: str, start_idx: int, length: int) -> None:
        for idx in range(start_idx, start_idx + length):
            covered.add((file_path, idx))

    # Deterministic iteration over candidate duplicate groups.
    for window, occurrences in sorted(
        window_map.items(),
        key=lambda item: (item[1][0][0], item[1][0][1], item[0]),
    ):
        if len(occurrences) < 2:
            continue

        base_file, base_idx = occurrences[0]
        base_entries = normalized_by_file[base_file]

        for other_file, other_idx in occurrences[1:]:
            if base_file == other_file and abs(other_idx - base_idx) < min_lines:
                continue
            if is_covered(base_file, base_idx, min_lines) and is_covered(
                other_file, other_idx, min_lines
            ):
                continue

            other_entries = normalized_by_file[other_file]
            length = min_lines
            while (
                base_idx + length < len(base_entries)
                and other_idx + length < len(other_entries)
                and base_entries[base_idx + length][1] == other_entries[other_idx + length][1]
                and not (
                    base_file == other_file
                    and base_idx <= other_idx < base_idx + length + 1
                )
            ):
                length += 1

            base_start_line = base_entries[base_idx][0]
            base_end_line = base_entries[base_idx + length - 1][0]
            other_start_line = other_entries[other_idx][0]
            other_end_line = other_entries[other_idx + length - 1][0]

            mark_covered(base_file, base_idx, length)
            mark_covered(other_file, other_idx, length)

            duplicates.append(
                {
                    "primary_file": base_file,
                    "primary_start": base_start_line,
                    "primary_end": base_end_line,
                    "other_file": other_file,
                    "other_start": other_start_line,
                    "other_end": other_end_line,
                    "matched_lines": length,
                }
            )

    return duplicates


def _ast_structural_tokens(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[str]:
    """Produce identifier- and literal-normalized AST tokens for a function body."""
    tokens: list[str] = []

    def walk_node(current: ast.AST) -> None:
        if isinstance(current, ast.Name):
            tokens.append("NAME")
            return
        if isinstance(current, ast.arg):
            tokens.append("ARG")
            return
        if isinstance(current, ast.Constant):
            tokens.append(f"CONST:{type(current.value).__name__}")
            return
        if isinstance(current, ast.Attribute):
            tokens.append("ATTR")
            walk_node(current.value)
            return
        tokens.append(type(current).__name__)
        for child in ast.iter_child_nodes(current):
            walk_node(child)

    for stmt in node.body:
        walk_node(stmt)

    return tokens


@dataclass(frozen=True)
class _FunctionSignature:
    file_path: str
    qualified_name: str
    start_line: int
    end_line: int
    line_count: int
    tokens: tuple[str, ...]


def _collect_function_signatures(
    tree: ast.Module,
    file_path: str,
    min_lines: int,
) -> list[_FunctionSignature]:
    signatures: list[_FunctionSignature] = []
    scope: list[str] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.ClassDef):
            scope.append(node.name)
            for child in node.body:
                visit(child)
            scope.pop()
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope.append(node.name)
            qualified_name = ".".join(scope)
            start_line = node.lineno
            end_line = node.end_lineno or start_line
            line_count = end_line - start_line + 1
            if line_count >= min_lines:
                tokens = tuple(_ast_structural_tokens(node))
                if len(tokens) >= 12:
                    signatures.append(
                        _FunctionSignature(
                            file_path=file_path,
                            qualified_name=qualified_name,
                            start_line=start_line,
                            end_line=end_line,
                            line_count=line_count,
                            tokens=tokens,
                        )
                    )
            for child in node.body:
                visit(child)
            scope.pop()
        else:
            for child in ast.iter_child_nodes(node):
                visit(child)

    for stmt in tree.body:
        visit(stmt)

    return signatures


def _spans_overlap(
    start_a: int,
    end_a: int,
    start_b: int,
    end_b: int,
) -> bool:
    return start_a <= end_b and start_b <= end_a


def _detect_near_duplicates(
    signatures: list[_FunctionSignature],
    similarity_threshold: float,
    exact_duplicates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Find structurally similar function/method pairs using normalized AST tokens."""
    exact_pairs: list[tuple[str, int, int, str, int, int]] = [
        (
            d["primary_file"],
            d["primary_start"],
            d["primary_end"],
            d["other_file"],
            d["other_start"],
            d["other_end"],
        )
        for d in exact_duplicates
    ]

    def already_exact(a: _FunctionSignature, b: _FunctionSignature) -> bool:
        for f1, s1, e1, f2, s2, e2 in exact_pairs:
            if (
                a.file_path == f1
                and b.file_path == f2
                and _spans_overlap(a.start_line, a.end_line, s1, e1)
                and _spans_overlap(b.start_line, b.end_line, s2, e2)
            ) or (
                a.file_path == f2
                and b.file_path == f1
                and _spans_overlap(a.start_line, a.end_line, s2, e2)
                and _spans_overlap(b.start_line, b.end_line, s1, e1)
            ):
                return True
        return False

    results: list[dict[str, Any]] = []
    signatures_sorted = sorted(
        signatures, key=lambda sig: (sig.file_path, sig.start_line, sig.qualified_name)
    )

    for i in range(len(signatures_sorted)):
        sig_a = signatures_sorted[i]
        for j in range(i + 1, len(signatures_sorted)):
            sig_b = signatures_sorted[j]
            if (
                sig_a.file_path == sig_b.file_path
                and _spans_overlap(
                    sig_a.start_line, sig_a.end_line, sig_b.start_line, sig_b.end_line
                )
            ):
                continue

            matcher = difflib.SequenceMatcher(None, sig_a.tokens, sig_b.tokens)
            if matcher.quick_ratio() < similarity_threshold:
                continue

            ratio = round(matcher.ratio(), 4)
            if ratio < similarity_threshold:
                continue
            if already_exact(sig_a, sig_b):
                continue

            results.append(
                {
                    "primary_file": sig_a.file_path,
                    "primary_symbol": sig_a.qualified_name,
                    "primary_start": sig_a.start_line,
                    "primary_end": sig_a.end_line,
                    "other_file": sig_b.file_path,
                    "other_symbol": sig_b.qualified_name,
                    "other_start": sig_b.start_line,
                    "other_end": sig_b.end_line,
                    "similarity": ratio,
                }
            )

    return results


@dataclass
class _PreparedFile:
    file_path: str
    status: str  # "ok", "syntax_error", "unsupported", or "error"
    source: str | None
    tree: ast.Module | None
    complexity_result: FileAnalysisResult | None
    line_metrics: LineMetrics
    error: DebtError | None


class TechnicalDebtAnalyzer:
    """Identifies maintainability issues and calculates explainable debt scores."""

    def __init__(self, thresholds: DebtThresholds | None = None) -> None:
        self.thresholds = thresholds if thresholds is not None else DebtThresholds()
        self._complexity_analyzer = ComplexityAnalyzer(
            complexity_threshold=self.thresholds.complexity_threshold,
            long_function_threshold=self.thresholds.long_function_threshold,
        )

    def analyze_source(
        self,
        source: str,
        file_path: str = "<string>",
    ) -> DebtReport:
        """Analyze raw Python source text as a single-item :class:`DebtReport`."""
        prepared = self._prepare_source(source, file_path)
        return self._build_report([prepared])

    def analyze_files(self, file_paths: Iterable[str | Path]) -> DebtReport:
        """Analyze one or more files from disk and return an aggregated :class:`DebtReport`."""
        prepared_files: list[_PreparedFile] = []
        seen: set[str] = set()

        for file_path in file_paths:
            path = Path(file_path)
            display_path = str(path)
            if display_path in seen:
                continue
            seen.add(display_path)
            prepared_files.append(self._prepare_file(path))

        prepared_files.sort(key=lambda item: item.file_path)
        return self._build_report(prepared_files)

    def _prepare_source(self, source: str, file_path: str) -> _PreparedFile:
        complexity_result = self._complexity_analyzer.analyze_source(
            source, file_path=file_path
        )
        if complexity_result.status != "ok":
            err = complexity_result.error
            return _PreparedFile(
                file_path=file_path,
                status=complexity_result.status,
                source=source,
                tree=None,
                complexity_result=complexity_result,
                line_metrics=complexity_result.line_metrics,
                error=DebtError(
                    type=err.type if err else "AnalysisError",
                    message=err.message if err else "Unable to analyze source.",
                    line=err.line if err else None,
                    offset=err.offset if err else None,
                ),
            )

        tree = ast.parse(source, filename=file_path)
        return _PreparedFile(
            file_path=file_path,
            status="ok",
            source=source,
            tree=tree,
            complexity_result=complexity_result,
            line_metrics=complexity_result.line_metrics,
            error=None,
        )

    def _prepare_file(self, path: Path) -> _PreparedFile:
        display_path = str(path)
        empty_metrics = LineMetrics(
            total_lines=0, blank_lines=0, comment_lines=0, code_lines=0
        )

        if path.suffix.lower() not in SUPPORTED_PYTHON_EXTENSIONS:
            return _PreparedFile(
                file_path=display_path,
                status="unsupported",
                source=None,
                tree=None,
                complexity_result=None,
                line_metrics=empty_metrics,
                error=DebtError(
                    type="UnsupportedFileType",
                    message=(
                        f"Unsupported file extension '{path.suffix or '(none)'}'. "
                        "TechnicalDebtAnalyzer currently supports Python files only."
                    ),
                ),
            )

        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return _PreparedFile(
                file_path=display_path,
                status="error",
                source=None,
                tree=None,
                complexity_result=None,
                line_metrics=empty_metrics,
                error=DebtError(type=type(exc).__name__, message=str(exc)),
            )

        return self._prepare_source(source, display_path)

    def _build_report(self, prepared_files: list[_PreparedFile]) -> DebtReport:
        t = self.thresholds
        findings_by_file: dict[str, list[DebtFinding]] = {
            pf.file_path: [] for pf in prepared_files
        }
        next_id = 1

        def add_finding(
            *,
            category: str,
            severity: str,
            confidence: str,
            file_path: str,
            symbol: str | None,
            start_line: int | None,
            end_line: int | None,
            metric_value: int | float,
            threshold: int | float,
            message: str,
            recommendation: str,
            related_locations: list[dict[str, Any]] | None = None,
        ) -> None:
            nonlocal next_id
            finding = DebtFinding(
                finding_id=f"TD-{next_id:03d}",
                category=category,
                severity=severity,
                confidence=confidence,
                file_path=file_path,
                symbol=symbol,
                start_line=start_line,
                end_line=end_line,
                metric_value=metric_value,
                threshold=threshold,
                points=SEVERITY_POINTS[severity],
                message=message,
                recommendation=recommendation,
                related_locations=related_locations or [],
            )
            next_id += 1
            findings_by_file[file_path].append(finding)

        normalized_by_file: dict[str, list[tuple[int, str]]] = {}
        function_signatures: list[_FunctionSignature] = []

        for pf in prepared_files:
            if pf.status != "ok" or pf.complexity_result is None or pf.tree is None or pf.source is None:
                continue

            # 1. File size check
            total_lines = pf.line_metrics.total_lines
            if total_lines > t.large_file_line_threshold:
                severity = (
                    "high" if total_lines > t.very_large_file_line_threshold else "medium"
                )
                threshold_used = (
                    t.very_large_file_line_threshold
                    if severity == "high"
                    else t.large_file_line_threshold
                )
                add_finding(
                    category="large_file",
                    severity=severity,
                    confidence="high",
                    file_path=pf.file_path,
                    symbol=Path(pf.file_path).name,
                    start_line=1,
                    end_line=total_lines,
                    metric_value=total_lines,
                    threshold=threshold_used,
                    message=f"File has {total_lines} lines (threshold: {t.large_file_line_threshold}).",
                    recommendation=(
                        "Split cohesive responsibilities into smaller focused modules "
                        "with clear public interfaces."
                    ),
                )

            # 2. Function/method complexity and length (reusing ComplexityAnalyzer results)
            for func in pf.complexity_result.functions:
                if func.cyclomatic_complexity > t.complexity_threshold:
                    if func.cyclomatic_complexity > t.critical_complexity_threshold:
                        severity = "critical"
                    elif func.cyclomatic_complexity > t.high_complexity_threshold:
                        severity = "high"
                    else:
                        severity = "medium"
                    add_finding(
                        category="high_complexity",
                        severity=severity,
                        confidence="high",
                        file_path=pf.file_path,
                        symbol=func.qualified_name,
                        start_line=func.start_line,
                        end_line=func.end_line,
                        metric_value=func.cyclomatic_complexity,
                        threshold=t.complexity_threshold,
                        message=(
                            f"{func.kind.capitalize()} '{func.qualified_name}' has cyclomatic "
                            f"complexity {func.cyclomatic_complexity} (threshold: {t.complexity_threshold})."
                        ),
                        recommendation=(
                            "Reduce branching by extracting helper functions, using early "
                            "returns/guard clauses, or replacing long conditional chains with dispatch maps."
                        ),
                    )

                if func.line_count > t.long_function_threshold:
                    severity = (
                        "high" if func.line_count > t.very_long_function_threshold else "medium"
                    )
                    add_finding(
                        category="long_function",
                        severity=severity,
                        confidence="high",
                        file_path=pf.file_path,
                        symbol=func.qualified_name,
                        start_line=func.start_line,
                        end_line=func.end_line,
                        metric_value=func.line_count,
                        threshold=t.long_function_threshold,
                        message=(
                            f"{func.kind.capitalize()} '{func.qualified_name}' spans "
                            f"{func.line_count} lines (threshold: {t.long_function_threshold})."
                        ),
                        recommendation=(
                            "Decompose into smaller single-purpose functions so each step "
                            "can be read, reasoned about, and unit-tested independently."
                        ),
                    )

            # 3. Overly large classes (line count and method count)
            for cls in pf.complexity_result.classes:
                if cls.line_count > t.large_class_line_threshold:
                    severity = (
                        "high" if cls.line_count > t.very_large_class_line_threshold else "medium"
                    )
                    add_finding(
                        category="large_class",
                        severity=severity,
                        confidence="high",
                        file_path=pf.file_path,
                        symbol=cls.qualified_name,
                        start_line=cls.start_line,
                        end_line=cls.end_line,
                        metric_value=cls.line_count,
                        threshold=t.large_class_line_threshold,
                        message=(
                            f"Class '{cls.qualified_name}' spans {cls.line_count} lines "
                            f"(threshold: {t.large_class_line_threshold})."
                        ),
                        recommendation=(
                            "Extract cohesive subsets of state and behavior into dedicated "
                            "collaborator classes or helper modules."
                        ),
                    )

                method_count = len(cls.methods)
                if method_count > t.large_class_method_threshold:
                    severity = (
                        "high"
                        if method_count > t.very_large_class_method_threshold
                        else "medium"
                    )
                    add_finding(
                        category="large_class",
                        severity=severity,
                        confidence="high",
                        file_path=pf.file_path,
                        symbol=cls.qualified_name,
                        start_line=cls.start_line,
                        end_line=cls.end_line,
                        metric_value=method_count,
                        threshold=t.large_class_method_threshold,
                        message=(
                            f"Class '{cls.qualified_name}' defines {method_count} direct methods "
                            f"(threshold: {t.large_class_method_threshold})."
                        ),
                        recommendation=(
                            "Review whether the class has multiple responsibilities and "
                            "split distinct concerns into smaller classes."
                        ),
                    )

            # 4. Heuristic unused imports
            for item in _detect_unused_imports(pf.tree, pf.file_path):
                add_finding(
                    category="unused_import",
                    severity="low",
                    confidence="heuristic",
                    file_path=pf.file_path,
                    symbol=item["bound_name"],
                    start_line=item["line"],
                    end_line=item["line"],
                    metric_value=1,
                    threshold=0,
                    message=(
                        f"Import '{item['display_target']}' (bound as '{item['bound_name']}') "
                        "appears unused in static AST analysis."
                    ),
                    recommendation=(
                        "Remove the import if unused. If it is kept for side effects, "
                        "dynamic lookup, or external re-export, verify explicitly or add it to __all__."
                    ),
                )

            normalized_by_file[pf.file_path] = _normalize_source_lines(pf.source)
            function_signatures.extend(
                _collect_function_signatures(
                    pf.tree, pf.file_path, t.duplicate_block_min_lines
                )
            )

        # 5. Exact duplicate code blocks (within and across files)
        exact_duplicates = _detect_exact_duplicates(
            normalized_by_file, t.duplicate_block_min_lines
        )
        for dup in exact_duplicates:
            severity = "high" if dup["matched_lines"] >= t.duplicate_block_min_lines * 2 else "medium"
            add_finding(
                category="duplicate_code",
                severity=severity,
                confidence="high",
                file_path=dup["primary_file"],
                symbol=None,
                start_line=dup["primary_start"],
                end_line=dup["primary_end"],
                metric_value=dup["matched_lines"],
                threshold=t.duplicate_block_min_lines,
                message=(
                    f"Exact duplicate block of {dup['matched_lines']} normalized code lines "
                    f"matches {dup['other_file']}:{dup['other_start']}-{dup['other_end']}."
                ),
                recommendation=(
                    "Extract the shared logic into a reusable helper function or module "
                    "and call it from both locations."
                ),
                related_locations=[
                    {
                        "file_path": dup["other_file"],
                        "start_line": dup["other_start"],
                        "end_line": dup["other_end"],
                    }
                ],
            )

        # 6. Near-duplicate AST clones
        near_duplicates = _detect_near_duplicates(
            function_signatures,
            t.near_duplicate_similarity_threshold,
            exact_duplicates,
        )
        for near in near_duplicates:
            add_finding(
                category="near_duplicate_code",
                severity="low",
                confidence="medium",
                file_path=near["primary_file"],
                symbol=near["primary_symbol"],
                start_line=near["primary_start"],
                end_line=near["primary_end"],
                metric_value=near["similarity"],
                threshold=t.near_duplicate_similarity_threshold,
                message=(
                    f"Function '{near['primary_symbol']}' is structurally similar "
                    f"({near['similarity']:.0%}) to '{near['other_symbol']}' in "
                    f"{near['other_file']}:{near['other_start']}-{near['other_end']}."
                ),
                recommendation=(
                    "Review both functions for shared logic; if they represent the same "
                    "behavior with minor variations, parameterize a common helper."
                ),
                related_locations=[
                    {
                        "file_path": near["other_file"],
                        "symbol": near["other_symbol"],
                        "start_line": near["other_start"],
                        "end_line": near["other_end"],
                    }
                ],
            )

        # Aggregate per-file and project totals
        file_results: list[FileDebtResult] = []
        all_findings: list[DebtFinding] = []
        total_lines = 0
        blank_lines = 0
        comment_lines = 0
        code_lines = 0
        analyzed_files = 0
        unsupported_files = 0
        error_files = 0

        for pf in prepared_files:
            file_findings = findings_by_file[pf.file_path]
            file_score = calculate_debt_score(file_findings, pf.line_metrics.code_lines)
            file_results.append(
                FileDebtResult(
                    file_path=pf.file_path,
                    status=pf.status,
                    line_metrics=pf.line_metrics,
                    debt_score=file_score,
                    findings=file_findings,
                    error=pf.error,
                )
            )
            all_findings.extend(file_findings)

            total_lines += pf.line_metrics.total_lines
            blank_lines += pf.line_metrics.blank_lines
            comment_lines += pf.line_metrics.comment_lines
            code_lines += pf.line_metrics.code_lines

            if pf.status == "ok":
                analyzed_files += 1
            elif pf.status == "unsupported":
                unsupported_files += 1
            else:
                error_files += 1

        overall_score = calculate_debt_score(all_findings, code_lines)
        findings_by_severity: dict[str, int] = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
        }
        findings_by_category: dict[str, int] = defaultdict(int)
        for finding in all_findings:
            findings_by_severity[finding.severity] = (
                findings_by_severity.get(finding.severity, 0) + 1
            )
            findings_by_category[finding.category] += 1

        return DebtReport(
            thresholds=t,
            total_files=len(prepared_files),
            analyzed_files=analyzed_files,
            unsupported_files=unsupported_files,
            error_files=error_files,
            line_metrics=LineMetrics(
                total_lines=total_lines,
                blank_lines=blank_lines,
                comment_lines=comment_lines,
                code_lines=code_lines,
            ),
            debt_score=overall_score,
            total_findings=len(all_findings),
            findings_by_severity=findings_by_severity,
            findings_by_category=dict(sorted(findings_by_category.items())),
            findings=all_findings,
            files=file_results,
        )


def analyze_technical_debt_source(
    source: str,
    file_path: str = "<string>",
    thresholds: DebtThresholds | None = None,
) -> DebtReport:
    """Convenience function to analyze technical debt in raw Python source text."""
    return TechnicalDebtAnalyzer(thresholds=thresholds).analyze_source(
        source, file_path=file_path
    )


def analyze_technical_debt_files(
    file_paths: Iterable[str | Path],
    thresholds: DebtThresholds | None = None,
) -> DebtReport:
    """Convenience function to analyze technical debt across multiple files."""
    return TechnicalDebtAnalyzer(thresholds=thresholds).analyze_files(file_paths)
