"""AST-based Python line metrics and cyclomatic complexity analyzer."""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_COMPLEXITY_THRESHOLD = 10
DEFAULT_LONG_FUNCTION_THRESHOLD = 50


@dataclass(frozen=True)
class AnalysisError:
    """Structured error information for files that could not be fully analyzed."""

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
class LineMetrics:
    """Line-level counts for a source file.

    Lines are classified exclusively so that
    ``total_lines == blank_lines + comment_lines + code_lines`` always holds.
    Inline comments (e.g. ``x = 1  # init``) and docstrings are counted as
    ``code_lines``.
    """

    total_lines: int
    blank_lines: int
    comment_lines: int
    code_lines: int

    def to_dict(self) -> dict[str, int]:
        """Convert line metrics to a JSON-serializable dictionary."""
        return {
            "total_lines": self.total_lines,
            "blank_lines": self.blank_lines,
            "comment_lines": self.comment_lines,
            "code_lines": self.code_lines,
        }


@dataclass(frozen=True)
class FunctionMetrics:
    """Metrics for a single Python function or method."""

    name: str
    qualified_name: str
    kind: str  # "function" or "method"
    class_name: str | None
    is_async: bool
    start_line: int
    end_line: int
    line_count: int
    cyclomatic_complexity: int
    is_complex: bool
    is_long: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert function metrics to a JSON-serializable dictionary."""
        return {
            "name": self.name,
            "qualified_name": self.qualified_name,
            "kind": self.kind,
            "class_name": self.class_name,
            "is_async": self.is_async,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "line_count": self.line_count,
            "cyclomatic_complexity": self.cyclomatic_complexity,
            "is_complex": self.is_complex,
            "is_long": self.is_long,
        }


@dataclass(frozen=True)
class ClassMetrics:
    """Metrics for a single Python class definition."""

    name: str
    qualified_name: str
    start_line: int
    end_line: int
    line_count: int
    methods: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert class metrics to a JSON-serializable dictionary."""
        return {
            "name": self.name,
            "qualified_name": self.qualified_name,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "line_count": self.line_count,
            "methods": list(self.methods),
        }


@dataclass
class FileAnalysisResult:
    """Analysis result for a single Python source file."""

    file_path: str
    status: str  # "ok", "syntax_error", or "error"
    line_metrics: LineMetrics
    functions: list[FunctionMetrics] = field(default_factory=list)
    classes: list[ClassMetrics] = field(default_factory=list)
    complex_functions: list[str] = field(default_factory=list)
    long_functions: list[str] = field(default_factory=list)
    error: AnalysisError | None = None

    @property
    def function_count(self) -> int:
        """Number of non-method functions (top-level and nested)."""
        return sum(1 for item in self.functions if item.kind == "function")

    @property
    def method_count(self) -> int:
        """Number of methods defined directly on classes."""
        return sum(1 for item in self.functions if item.kind == "method")

    @property
    def class_count(self) -> int:
        """Number of class definitions found in the file."""
        return len(self.classes)

    def to_dict(self) -> dict[str, Any]:
        """Convert file analysis result to a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "status": self.status,
            "line_metrics": self.line_metrics.to_dict(),
            "summary": {
                "function_count": self.function_count,
                "method_count": self.method_count,
                "class_count": self.class_count,
                "complex_function_count": len(self.complex_functions),
                "long_function_count": len(self.long_functions),
            },
            "functions": [item.to_dict() for item in self.functions],
            "classes": [item.to_dict() for item in self.classes],
            "complex_functions": list(self.complex_functions),
            "long_functions": list(self.long_functions),
            "error": self.error.to_dict() if self.error is not None else None,
        }


@dataclass
class AnalysisReport:
    """Aggregated analysis report across one or more Python source files."""

    complexity_threshold: int
    long_function_threshold: int
    total_files: int
    analyzed_files: int
    error_files: int
    line_metrics: LineMetrics
    total_functions: int
    total_methods: int
    total_classes: int
    complex_functions: list[dict[str, Any]] = field(default_factory=list)
    long_functions: list[dict[str, Any]] = field(default_factory=list)
    files: list[FileAnalysisResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert the full analysis report to a JSON-serializable dictionary."""
        return {
            "complexity_threshold": self.complexity_threshold,
            "long_function_threshold": self.long_function_threshold,
            "total_files": self.total_files,
            "analyzed_files": self.analyzed_files,
            "error_files": self.error_files,
            "line_metrics": self.line_metrics.to_dict(),
            "total_functions": self.total_functions,
            "total_methods": self.total_methods,
            "total_classes": self.total_classes,
            "complex_functions": list(self.complex_functions),
            "long_functions": list(self.long_functions),
            "files": [file_result.to_dict() for file_result in self.files],
        }


def count_lines(source: str) -> LineMetrics:
    """Count total, blank, comment, and code lines in Python source text."""
    lines = source.splitlines()
    blank_lines = 0
    comment_lines = 0

    for line in lines:
        stripped = line.strip()
        if not stripped:
            blank_lines += 1
        elif stripped.startswith("#"):
            comment_lines += 1

    total_lines = len(lines)
    code_lines = total_lines - blank_lines - comment_lines

    return LineMetrics(
        total_lines=total_lines,
        blank_lines=blank_lines,
        comment_lines=comment_lines,
        code_lines=code_lines,
    )


def _is_wildcard_match_case(case: ast.match_case) -> bool:
    """Return True if ``case`` is an unguarded wildcard ``case _:`` branch."""
    return (
        isinstance(case.pattern, ast.MatchAs)
        and case.pattern.pattern is None
        and case.pattern.name is None
        and case.guard is None
    )


def calculate_cyclomatic_complexity(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> int:
    """Calculate McCabe cyclomatic complexity for a single function AST node.

    Complexity starts at ``1`` and increases for each decision point inside
    the function body. Nested function and class definitions are skipped so
    their internal branches do not inflate the enclosing function's score.

    Counted constructs:
      - ``if`` / ``elif`` (``ast.If``)
      - ``for`` / ``async for`` (``ast.For``, ``ast.AsyncFor``)
      - ``while`` (``ast.While``)
      - ``except`` handlers (``ast.ExceptHandler``)
      - Conditional expressions ``a if cond else b`` (``ast.IfExp``)
      - Comprehension clauses and their ``if`` filters (``ast.comprehension``)
      - Boolean operators ``and`` / ``or`` (``len(node.values) - 1``)
      - Non-wildcard ``match``/``case`` branches (``ast.match_case``)
    """
    complexity = 1

    def visit(current: ast.AST) -> None:
        nonlocal complexity

        # Do not descend into nested scopes; they are analyzed independently.
        if current is not node and isinstance(
            current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            return

        if isinstance(
            current,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.IfExp,
            ),
        ):
            complexity += 1
        elif isinstance(current, ast.BoolOp):
            complexity += len(current.values) - 1
        elif isinstance(current, ast.comprehension):
            complexity += 1 + len(current.ifs)
        elif isinstance(current, ast.match_case):
            if not _is_wildcard_match_case(current):
                complexity += 1

        for child in ast.iter_child_nodes(current):
            visit(child)

    for statement in node.body:
        visit(statement)

    return complexity


def _get_node_line_span(node: ast.AST) -> tuple[int, int, int]:
    """Return ``(start_line, end_line, line_count)`` for an AST node."""
    start_line = getattr(node, "lineno", 1)
    end_line = getattr(node, "end_lineno", start_line)
    if end_line is None or end_line < start_line:
        end_line = start_line
    return start_line, end_line, (end_line - start_line + 1)


class _DefinitionCollector:
    """Walks a module AST while tracking class/function scopes."""

    def __init__(
        self,
        complexity_threshold: int,
        long_function_threshold: int,
    ) -> None:
        self.complexity_threshold = complexity_threshold
        self.long_function_threshold = long_function_threshold
        self.functions: list[FunctionMetrics] = []
        self.classes: list[ClassMetrics] = []
        self._scope_stack: list[tuple[str, str]] = []  # ("class"|"function", name)

    def collect(self, tree: ast.Module) -> tuple[list[FunctionMetrics], list[ClassMetrics]]:
        """Collect all functions, methods, and classes from ``tree``."""
        for statement in tree.body:
            self._visit_node(statement)
        return self.functions, self.classes

    def _current_qualified_prefix(self) -> str:
        return ".".join(name for _, name in self._scope_stack)

    def _visit_node(self, node: ast.AST) -> None:
        if isinstance(node, ast.ClassDef):
            self._visit_class(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._visit_function(node)
        else:
            for child in ast.iter_child_nodes(node):
                self._visit_node(child)

    def _visit_class(self, node: ast.ClassDef) -> None:
        prefix = self._current_qualified_prefix()
        qualified_name = f"{prefix}.{node.name}" if prefix else node.name
        start_line, end_line, line_count = _get_node_line_span(node)

        direct_methods = [
            stmt.name
            for stmt in node.body
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        self.classes.append(
            ClassMetrics(
                name=node.name,
                qualified_name=qualified_name,
                start_line=start_line,
                end_line=end_line,
                line_count=line_count,
                methods=direct_methods,
            )
        )

        self._scope_stack.append(("class", node.name))
        try:
            for statement in node.body:
                self._visit_node(statement)
        finally:
            self._scope_stack.pop()

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        prefix = self._current_qualified_prefix()
        qualified_name = f"{prefix}.{node.name}" if prefix else node.name

        if self._scope_stack and self._scope_stack[-1][0] == "class":
            kind = "method"
            class_name: str | None = prefix
        else:
            kind = "function"
            class_name = None

        start_line, end_line, line_count = _get_node_line_span(node)
        complexity = calculate_cyclomatic_complexity(node)

        self.functions.append(
            FunctionMetrics(
                name=node.name,
                qualified_name=qualified_name,
                kind=kind,
                class_name=class_name,
                is_async=isinstance(node, ast.AsyncFunctionDef),
                start_line=start_line,
                end_line=end_line,
                line_count=line_count,
                cyclomatic_complexity=complexity,
                is_complex=complexity > self.complexity_threshold,
                is_long=line_count > self.long_function_threshold,
            )
        )

        self._scope_stack.append(("function", node.name))
        try:
            for statement in node.body:
                self._visit_node(statement)
        finally:
            self._scope_stack.pop()


def _validate_threshold(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}.")
    return value


class ComplexityAnalyzer:
    """Analyzes Python source code for line metrics and cyclomatic complexity."""

    def __init__(
        self,
        complexity_threshold: int = DEFAULT_COMPLEXITY_THRESHOLD,
        long_function_threshold: int = DEFAULT_LONG_FUNCTION_THRESHOLD,
    ) -> None:
        """Initialize the analyzer with configurable warning thresholds.

        Functions are flagged when their cyclomatic complexity is strictly
        greater than ``complexity_threshold`` or their line count is strictly
        greater than ``long_function_threshold``.
        """
        self.complexity_threshold = _validate_threshold(
            "complexity_threshold", complexity_threshold
        )
        self.long_function_threshold = _validate_threshold(
            "long_function_threshold", long_function_threshold
        )

    def analyze_source(
        self,
        source: str,
        file_path: str = "<string>",
    ) -> FileAnalysisResult:
        """Analyze raw Python source text and return a :class:`FileAnalysisResult`."""
        line_metrics = count_lines(source)

        try:
            tree = ast.parse(source, filename=file_path)
        except SyntaxError as exc:
            return FileAnalysisResult(
                file_path=file_path,
                status="syntax_error",
                line_metrics=line_metrics,
                error=AnalysisError(
                    type="SyntaxError",
                    message=exc.msg or str(exc),
                    line=exc.lineno,
                    offset=exc.offset,
                ),
            )

        collector = _DefinitionCollector(
            complexity_threshold=self.complexity_threshold,
            long_function_threshold=self.long_function_threshold,
        )
        functions, classes = collector.collect(tree)

        complex_functions = [
            item.qualified_name for item in functions if item.is_complex
        ]
        long_functions = [
            item.qualified_name for item in functions if item.is_long
        ]

        return FileAnalysisResult(
            file_path=file_path,
            status="ok",
            line_metrics=line_metrics,
            functions=functions,
            classes=classes,
            complex_functions=complex_functions,
            long_functions=long_functions,
        )

    def analyze_file(self, file_path: str | Path) -> FileAnalysisResult:
        """Read and analyze a single Python source file from disk."""
        path = Path(file_path)
        display_path = str(path)

        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return FileAnalysisResult(
                file_path=display_path,
                status="error",
                line_metrics=LineMetrics(
                    total_lines=0,
                    blank_lines=0,
                    comment_lines=0,
                    code_lines=0,
                ),
                error=AnalysisError(
                    type=type(exc).__name__,
                    message=str(exc),
                ),
            )

        return self.analyze_source(source, file_path=display_path)

    def analyze_files(self, file_paths: Iterable[str | Path]) -> AnalysisReport:
        """Analyze multiple Python source files and aggregate their metrics."""
        file_results: list[FileAnalysisResult] = []
        total_lines = 0
        blank_lines = 0
        comment_lines = 0
        code_lines = 0
        total_functions = 0
        total_methods = 0
        total_classes = 0
        analyzed_files = 0
        error_files = 0
        complex_functions: list[dict[str, Any]] = []
        long_functions: list[dict[str, Any]] = []

        for file_path in file_paths:
            result = self.analyze_file(file_path)
            file_results.append(result)

            total_lines += result.line_metrics.total_lines
            blank_lines += result.line_metrics.blank_lines
            comment_lines += result.line_metrics.comment_lines
            code_lines += result.line_metrics.code_lines

            if result.status == "ok":
                analyzed_files += 1
            else:
                error_files += 1

            total_functions += result.function_count
            total_methods += result.method_count
            total_classes += result.class_count

            for func in result.functions:
                if func.is_complex:
                    complex_functions.append(
                        {
                            "file_path": result.file_path,
                            "qualified_name": func.qualified_name,
                            "kind": func.kind,
                            "cyclomatic_complexity": func.cyclomatic_complexity,
                            "start_line": func.start_line,
                            "end_line": func.end_line,
                        }
                    )
                if func.is_long:
                    long_functions.append(
                        {
                            "file_path": result.file_path,
                            "qualified_name": func.qualified_name,
                            "kind": func.kind,
                            "line_count": func.line_count,
                            "start_line": func.start_line,
                            "end_line": func.end_line,
                        }
                    )

        return AnalysisReport(
            complexity_threshold=self.complexity_threshold,
            long_function_threshold=self.long_function_threshold,
            total_files=len(file_results),
            analyzed_files=analyzed_files,
            error_files=error_files,
            line_metrics=LineMetrics(
                total_lines=total_lines,
                blank_lines=blank_lines,
                comment_lines=comment_lines,
                code_lines=code_lines,
            ),
            total_functions=total_functions,
            total_methods=total_methods,
            total_classes=total_classes,
            complex_functions=complex_functions,
            long_functions=long_functions,
            files=file_results,
        )


def analyze_python_source(
    source: str,
    file_path: str = "<string>",
    complexity_threshold: int = DEFAULT_COMPLEXITY_THRESHOLD,
    long_function_threshold: int = DEFAULT_LONG_FUNCTION_THRESHOLD,
) -> FileAnalysisResult:
    """Convenience function to analyze raw Python source text."""
    analyzer = ComplexityAnalyzer(
        complexity_threshold=complexity_threshold,
        long_function_threshold=long_function_threshold,
    )
    return analyzer.analyze_source(source, file_path=file_path)


def analyze_python_file(
    file_path: str | Path,
    complexity_threshold: int = DEFAULT_COMPLEXITY_THRESHOLD,
    long_function_threshold: int = DEFAULT_LONG_FUNCTION_THRESHOLD,
) -> FileAnalysisResult:
    """Convenience function to analyze a single Python source file."""
    analyzer = ComplexityAnalyzer(
        complexity_threshold=complexity_threshold,
        long_function_threshold=long_function_threshold,
    )
    return analyzer.analyze_file(file_path)


def analyze_python_files(
    file_paths: Iterable[str | Path],
    complexity_threshold: int = DEFAULT_COMPLEXITY_THRESHOLD,
    long_function_threshold: int = DEFAULT_LONG_FUNCTION_THRESHOLD,
) -> AnalysisReport:
    """Convenience function to analyze multiple Python source files."""
    analyzer = ComplexityAnalyzer(
        complexity_threshold=complexity_threshold,
        long_function_threshold=long_function_threshold,
    )
    return analyzer.analyze_files(file_paths)
