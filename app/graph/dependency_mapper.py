"""AST-based Python dependency mapper and NetworkX directed graph builder."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
import sys
from typing import Any

import networkx as nx

DEFAULT_HIGH_CONNECTIVITY_THRESHOLD = 3


@dataclass(frozen=True)
class DependencyError:
    """Structured error information for files that could not be fully parsed."""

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
class RawImport:
    """Raw import statement extracted directly from a Python AST."""

    statement_type: str  # "import" or "from_import"
    module: str
    imported_name: str | None
    alias: str | None
    level: int
    is_relative: bool
    line: int

    def display_target(self) -> str:
        """Return a readable representation of the import target."""
        prefix = "." * self.level
        if self.statement_type == "from_import":
            if self.module and self.imported_name:
                return f"{prefix}{self.module}.{self.imported_name}"
            if self.module:
                return f"{prefix}{self.module}"
            return f"{prefix}{self.imported_name or ''}"
        return self.module


@dataclass(frozen=True)
class ImportRecord:
    """Resolved and classified import entry for a Python source file."""

    statement_type: str  # "import" or "from_import"
    module: str
    imported_name: str | None
    alias: str | None
    level: int
    is_relative: bool
    line: int
    category: str  # "internal", "external", or "unresolved"
    resolved_module: str | None = None
    resolved_file: str | None = None
    is_stdlib: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert import record to a JSON-serializable dictionary."""
        return {
            "statement_type": self.statement_type,
            "module": self.module,
            "imported_name": self.imported_name,
            "alias": self.alias,
            "level": self.level,
            "is_relative": self.is_relative,
            "line": self.line,
            "category": self.category,
            "resolved_module": self.resolved_module,
            "resolved_file": self.resolved_file,
            "is_stdlib": self.is_stdlib,
        }


@dataclass
class FileDependencyResult:
    """Dependency analysis result for a single Python source file."""

    file_path: str
    module: str
    status: str  # "ok", "syntax_error", or "error"
    imports: list[ImportRecord] = field(default_factory=list)
    internal_dependencies: list[str] = field(default_factory=list)
    external_libraries: list[str] = field(default_factory=list)
    unresolved_imports: list[ImportRecord] = field(default_factory=list)
    error: DependencyError | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert file dependency result to a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "module": self.module,
            "status": self.status,
            "imports": [item.to_dict() for item in self.imports],
            "internal_dependencies": list(self.internal_dependencies),
            "external_libraries": list(self.external_libraries),
            "unresolved_imports": [item.to_dict() for item in self.unresolved_imports],
            "error": self.error.to_dict() if self.error is not None else None,
        }


@dataclass(frozen=True)
class ModuleConnectivity:
    """Degree metrics describing how connected a project module is."""

    file_path: str
    module: str
    in_degree: int
    out_degree: int
    total_degree: int
    is_highly_connected: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert connectivity metrics to a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "module": self.module,
            "in_degree": self.in_degree,
            "out_degree": self.out_degree,
            "total_degree": self.total_degree,
            "is_highly_connected": self.is_highly_connected,
        }


@dataclass
class DependencyReport:
    """Complete dependency graph analysis report for a set of Python files.

    ``graph`` holds the live :class:`networkx.DiGraph` for programmatic graph
    queries and is intentionally excluded from :meth:`to_dict` so that the
    dictionary representation remains strictly JSON-serializable.
    """

    repository_root: str
    high_connectivity_threshold: int
    total_files: int
    analyzed_files: int
    error_files: int
    node_count: int
    edge_count: int
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    file_dependencies: dict[str, list[str]]
    external_libraries: list[str]
    standard_libraries: list[str]
    third_party_libraries: list[str]
    unresolved_imports: list[dict[str, Any]]
    circular_dependencies: list[list[str]]
    module_connectivity: list[ModuleConnectivity]
    highly_connected_modules: list[ModuleConnectivity]
    files: list[FileDependencyResult]
    graph: nx.DiGraph = field(repr=False)

    def to_dict(self) -> dict[str, Any]:
        """Convert the dependency report to a JSON-serializable dictionary."""
        return {
            "repository_root": self.repository_root,
            "high_connectivity_threshold": self.high_connectivity_threshold,
            "total_files": self.total_files,
            "analyzed_files": self.analyzed_files,
            "error_files": self.error_files,
            "graph": {
                "node_count": self.node_count,
                "edge_count": self.edge_count,
                "nodes": list(self.nodes),
                "edges": list(self.edges),
            },
            "file_dependencies": {
                key: list(values) for key, values in self.file_dependencies.items()
            },
            "external_libraries": list(self.external_libraries),
            "standard_libraries": list(self.standard_libraries),
            "third_party_libraries": list(self.third_party_libraries),
            "unresolved_imports": list(self.unresolved_imports),
            "circular_dependencies": [list(cycle) for cycle in self.circular_dependencies],
            "module_connectivity": [item.to_dict() for item in self.module_connectivity],
            "highly_connected_modules": [
                item.to_dict() for item in self.highly_connected_modules
            ],
            "files": [file_result.to_dict() for file_result in self.files],
        }


def _validate_threshold(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}.")
    return value


def path_to_module_name(relative_path: str | Path) -> str:
    """Convert a repository-relative Python file path to a dotted module name.

    Examples:
        ``app/scanner/language_map.py`` -> ``app.scanner.language_map``
        ``app/scanner/__init__.py``     -> ``app.scanner``
        ``main.py``                     -> ``main``
    """
    path = Path(relative_path)
    parts = list(path.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def extract_imports(tree: ast.AST) -> list[RawImport]:
    """Extract all ``import`` and ``from ... import ...`` entries from an AST."""
    extracted: list[RawImport] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                extracted.append(
                    RawImport(
                        statement_type="import",
                        module=alias.name,
                        imported_name=None,
                        alias=alias.asname,
                        level=0,
                        is_relative=False,
                        line=node.lineno,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            module_name = node.module or ""
            for alias in node.names:
                extracted.append(
                    RawImport(
                        statement_type="from_import",
                        module=module_name,
                        imported_name=alias.name,
                        alias=alias.asname,
                        level=node.level,
                        is_relative=node.level > 0,
                        line=node.lineno,
                    )
                )

    extracted.sort(
        key=lambda item: (
            item.line,
            item.statement_type,
            item.module,
            item.imported_name or "",
        )
    )
    return extracted


def _resolve_relative_base(
    source_module: str,
    is_package: bool,
    level: int,
) -> str | None:
    """Resolve the package prefix for a relative import, or ``None`` if it escapes root."""
    if is_package:
        current_package = source_module
    else:
        current_package = source_module.rpartition(".")[0]

    package_parts = current_package.split(".") if current_package else []
    ascend = level - 1

    if ascend > len(package_parts):
        return None

    if ascend == 0:
        return ".".join(package_parts)

    return ".".join(package_parts[: len(package_parts) - ascend])


def _first_matching_module(
    candidates: Iterable[str],
    module_to_file: dict[str, str],
) -> tuple[str, str] | None:
    for candidate in candidates:
        if candidate and candidate in module_to_file:
            return candidate, module_to_file[candidate]
    return None


def resolve_import(
    raw_import: RawImport,
    source_module: str,
    is_package: bool,
    module_to_file: dict[str, str],
    top_level_packages: set[str],
) -> ImportRecord:
    """Classify and resolve a single :class:`RawImport` against the project index.

    Resolution rules:
      1. Relative imports (``level > 0``) resolve against the importing file's
         package. If the import escapes the repository root or does not match
         any indexed project module, it is marked ``"unresolved"``.
      2. Absolute imports matching an indexed project module/file are marked
         ``"internal"``.
      3. Absolute imports whose top-level name belongs to the project's root
         packages/modules but match no indexed file are marked ``"unresolved"``.
      4. All other absolute imports are marked ``"external"``, with
         ``is_stdlib`` indicating membership in ``sys.stdlib_module_names``.
    """
    if raw_import.is_relative:
        base_package = _resolve_relative_base(source_module, is_package, raw_import.level)
        if base_package is None:
            return ImportRecord(
                statement_type=raw_import.statement_type,
                module=raw_import.module,
                imported_name=raw_import.imported_name,
                alias=raw_import.alias,
                level=raw_import.level,
                is_relative=True,
                line=raw_import.line,
                category="unresolved",
            )

        target_module = (
            f"{base_package}.{raw_import.module}"
            if base_package and raw_import.module
            else (base_package or raw_import.module)
        )

        candidates: list[str] = []
        if raw_import.imported_name and raw_import.imported_name != "*":
            candidates.append(
                f"{target_module}.{raw_import.imported_name}"
                if target_module
                else raw_import.imported_name
            )
        if target_module:
            candidates.append(target_module)

        matched = _first_matching_module(candidates, module_to_file)
        if matched is not None:
            resolved_module, resolved_file = matched
            return ImportRecord(
                statement_type=raw_import.statement_type,
                module=raw_import.module,
                imported_name=raw_import.imported_name,
                alias=raw_import.alias,
                level=raw_import.level,
                is_relative=True,
                line=raw_import.line,
                category="internal",
                resolved_module=resolved_module,
                resolved_file=resolved_file,
            )

        return ImportRecord(
            statement_type=raw_import.statement_type,
            module=raw_import.module,
            imported_name=raw_import.imported_name,
            alias=raw_import.alias,
            level=raw_import.level,
            is_relative=True,
            line=raw_import.line,
            category="unresolved",
        )

    # Absolute import
    candidates = []
    if (
        raw_import.statement_type == "from_import"
        and raw_import.imported_name
        and raw_import.imported_name != "*"
    ):
        candidates.append(f"{raw_import.module}.{raw_import.imported_name}")
    candidates.append(raw_import.module)

    matched = _first_matching_module(candidates, module_to_file)
    if matched is not None:
        resolved_module, resolved_file = matched
        return ImportRecord(
            statement_type=raw_import.statement_type,
            module=raw_import.module,
            imported_name=raw_import.imported_name,
            alias=raw_import.alias,
            level=0,
            is_relative=False,
            line=raw_import.line,
            category="internal",
            resolved_module=resolved_module,
            resolved_file=resolved_file,
        )

    root_name = raw_import.module.split(".", 1)[0]
    if root_name in top_level_packages:
        return ImportRecord(
            statement_type=raw_import.statement_type,
            module=raw_import.module,
            imported_name=raw_import.imported_name,
            alias=raw_import.alias,
            level=0,
            is_relative=False,
            line=raw_import.line,
            category="unresolved",
        )

    return ImportRecord(
        statement_type=raw_import.statement_type,
        module=raw_import.module,
        imported_name=raw_import.imported_name,
        alias=raw_import.alias,
        level=0,
        is_relative=False,
        line=raw_import.line,
        category="external",
        resolved_module=root_name,
        is_stdlib=root_name in sys.stdlib_module_names,
    )


def _canonicalize_cycles(raw_cycles: Iterable[list[str]]) -> list[list[str]]:
    """Rotate and sort directed cycles so output ordering is deterministic."""
    normalized: list[list[str]] = []
    for cycle in raw_cycles:
        if not cycle:
            continue
        min_index = min(range(len(cycle)), key=lambda idx: cycle[idx])
        rotated = cycle[min_index:] + cycle[:min_index]
        normalized.append(rotated)

    normalized.sort(key=lambda cycle: (len(cycle), tuple(cycle)))
    return normalized


class DependencyMapper:
    """Builds a directed file-level dependency graph for Python source files."""

    def __init__(
        self,
        high_connectivity_threshold: int = DEFAULT_HIGH_CONNECTIVITY_THRESHOLD,
    ) -> None:
        """Initialize the dependency mapper.

        Args:
            high_connectivity_threshold: Minimum total degree (``in_degree +
                out_degree``) required for a module to be flagged as highly
                connected. Must be a positive integer.
        """
        self.high_connectivity_threshold = _validate_threshold(
            "high_connectivity_threshold", high_connectivity_threshold
        )

    def _normalize_file_entry(
        self,
        root: Path,
        file_path: str | Path,
    ) -> tuple[Path, str]:
        """Return ``(absolute_path, relative_posix_path)`` for a project file."""
        path = Path(file_path)
        if path.is_absolute():
            abs_path = path.resolve()
        else:
            abs_path = (root / path).resolve()

        try:
            rel_posix = abs_path.relative_to(root).as_posix()
        except ValueError:
            rel_posix = path.as_posix()

        return abs_path, rel_posix

    def map_dependencies(
        self,
        repository_root: str | Path,
        file_paths: Iterable[str | Path],
    ) -> DependencyReport:
        """Analyze imports across ``file_paths`` and return a :class:`DependencyReport`."""
        root = Path(repository_root).expanduser().resolve()

        entries: list[tuple[Path, str, str, bool]] = []
        module_to_file: dict[str, str] = {}
        top_level_packages: set[str] = set()
        seen_rel_paths: set[str] = set()

        for file_path in file_paths:
            abs_path, rel_path = self._normalize_file_entry(root, file_path)
            if rel_path in seen_rel_paths:
                continue
            seen_rel_paths.add(rel_path)

            module_name = path_to_module_name(rel_path)
            is_package = Path(rel_path).name == "__init__.py"
            entries.append((abs_path, rel_path, module_name, is_package))

            if module_name:
                module_to_file[module_name] = rel_path
                top_level_packages.add(module_name.split(".", 1)[0])

        entries.sort(key=lambda item: item[1])

        graph = nx.DiGraph()
        for _, rel_path, module_name, _ in entries:
            graph.add_node(rel_path, module=module_name)

        file_results: list[FileDependencyResult] = []
        file_dependencies: dict[str, list[str]] = {}
        all_external: set[str] = set()
        all_stdlib: set[str] = set()
        all_third_party: set[str] = set()
        all_unresolved: list[dict[str, Any]] = []
        analyzed_files = 0
        error_files = 0

        for abs_path, rel_path, module_name, is_package in entries:
            try:
                source = abs_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                error_files += 1
                file_dependencies[rel_path] = []
                file_results.append(
                    FileDependencyResult(
                        file_path=rel_path,
                        module=module_name,
                        status="error",
                        error=DependencyError(
                            type=type(exc).__name__,
                            message=str(exc),
                        ),
                    )
                )
                continue

            try:
                tree = ast.parse(source, filename=rel_path)
            except SyntaxError as exc:
                error_files += 1
                file_dependencies[rel_path] = []
                file_results.append(
                    FileDependencyResult(
                        file_path=rel_path,
                        module=module_name,
                        status="syntax_error",
                        error=DependencyError(
                            type="SyntaxError",
                            message=exc.msg or str(exc),
                            line=exc.lineno,
                            offset=exc.offset,
                        ),
                    )
                )
                continue

            analyzed_files += 1
            raw_imports = extract_imports(tree)
            records: list[ImportRecord] = []
            internal_targets: set[str] = set()
            external_libs: set[str] = set()
            unresolved_records: list[ImportRecord] = []
            edge_details: dict[str, tuple[set[str], set[int]]] = defaultdict(
                lambda: (set(), set())
            )

            for raw_import in raw_imports:
                record = resolve_import(
                    raw_import=raw_import,
                    source_module=module_name,
                    is_package=is_package,
                    module_to_file=module_to_file,
                    top_level_packages=top_level_packages,
                )
                records.append(record)

                if record.category == "internal" and record.resolved_file is not None:
                    if record.resolved_file != rel_path:
                        internal_targets.add(record.resolved_file)
                        names, lines = edge_details[record.resolved_file]
                        names.add(raw_import.display_target())
                        lines.add(raw_import.line)
                elif record.category == "external" and record.resolved_module is not None:
                    lib = record.resolved_module
                    external_libs.add(lib)
                    all_external.add(lib)
                    if record.is_stdlib:
                        all_stdlib.add(lib)
                    else:
                        all_third_party.add(lib)
                elif record.category == "unresolved":
                    unresolved_records.append(record)
                    unresolved_entry = record.to_dict()
                    unresolved_entry["file_path"] = rel_path
                    all_unresolved.append(unresolved_entry)

            for target_file in sorted(internal_targets):
                names, lines = edge_details[target_file]
                graph.add_edge(
                    rel_path,
                    target_file,
                    imported_names=sorted(names),
                    lines=sorted(lines),
                )

            sorted_internal = sorted(internal_targets)
            file_dependencies[rel_path] = sorted_internal

            file_results.append(
                FileDependencyResult(
                    file_path=rel_path,
                    module=module_name,
                    status="ok",
                    imports=records,
                    internal_dependencies=sorted_internal,
                    external_libraries=sorted(external_libs),
                    unresolved_imports=unresolved_records,
                )
            )

        circular_dependencies = _canonicalize_cycles(nx.simple_cycles(graph))

        module_connectivity: list[ModuleConnectivity] = []
        for node_id in sorted(graph.nodes):
            in_deg = int(graph.in_degree(node_id))
            out_deg = int(graph.out_degree(node_id))
            total_deg = in_deg + out_deg
            module_name = str(graph.nodes[node_id].get("module", ""))
            is_high = total_deg >= self.high_connectivity_threshold

            graph.nodes[node_id]["in_degree"] = in_deg
            graph.nodes[node_id]["out_degree"] = out_deg
            graph.nodes[node_id]["total_degree"] = total_deg

            module_connectivity.append(
                ModuleConnectivity(
                    file_path=node_id,
                    module=module_name,
                    in_degree=in_deg,
                    out_degree=out_deg,
                    total_degree=total_deg,
                    is_highly_connected=is_high,
                )
            )

        module_connectivity.sort(
            key=lambda item: (-item.total_degree, -item.in_degree, item.file_path)
        )
        highly_connected_modules = [
            item for item in module_connectivity if item.is_highly_connected
        ]

        nodes_data = [
            {
                "id": node_id,
                "module": attrs.get("module", ""),
                "in_degree": attrs.get("in_degree", 0),
                "out_degree": attrs.get("out_degree", 0),
                "total_degree": attrs.get("total_degree", 0),
            }
            for node_id, attrs in sorted(graph.nodes(data=True), key=lambda pair: pair[0])
        ]

        edges_data = [
            {
                "source": source,
                "target": target,
                "imported_names": list(attrs.get("imported_names", [])),
                "lines": list(attrs.get("lines", [])),
            }
            for source, target, attrs in sorted(
                graph.edges(data=True), key=lambda triple: (triple[0], triple[1])
            )
        ]

        return DependencyReport(
            repository_root=str(root),
            high_connectivity_threshold=self.high_connectivity_threshold,
            total_files=len(entries),
            analyzed_files=analyzed_files,
            error_files=error_files,
            node_count=graph.number_of_nodes(),
            edge_count=graph.number_of_edges(),
            nodes=nodes_data,
            edges=edges_data,
            file_dependencies=file_dependencies,
            external_libraries=sorted(all_external),
            standard_libraries=sorted(all_stdlib),
            third_party_libraries=sorted(all_third_party),
            unresolved_imports=all_unresolved,
            circular_dependencies=circular_dependencies,
            module_connectivity=module_connectivity,
            highly_connected_modules=highly_connected_modules,
            files=file_results,
            graph=graph,
        )


def map_repository_dependencies(
    repository_root: str | Path,
    file_paths: Iterable[str | Path],
    high_connectivity_threshold: int = DEFAULT_HIGH_CONNECTIVITY_THRESHOLD,
) -> DependencyReport:
    """Convenience function to map dependencies across Python files."""
    mapper = DependencyMapper(
        high_connectivity_threshold=high_connectivity_threshold
    )
    return mapper.map_dependencies(repository_root, file_paths)
