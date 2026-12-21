"""Repository scanner for recursively inspecting local source code repositories."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
import os
from pathlib import Path
import stat
from typing import Any

from .language_map import (
    DEFAULT_IGNORED_DIRS,
    detect_language,
    get_file_extension,
)


class RepositoryScanError(Exception):
    """Base exception for repository scanning failures."""


class InvalidRepositoryPathError(RepositoryScanError):
    """Raised when the provided repository path is empty, missing, or not a directory."""


class RepositoryPermissionError(RepositoryScanError):
    """Raised when the root repository directory cannot be accessed due to permissions."""


@dataclass(frozen=True)
class FileInfo:
    """Metadata collected for a single scanned file."""

    relative_path: str
    name: str
    extension: str
    language: str

    def to_dict(self) -> dict[str, str]:
        """Convert file metadata to a JSON-serializable dictionary."""
        return {
            "relative_path": self.relative_path,
            "name": self.name,
            "extension": self.extension,
            "language": self.language,
        }


@dataclass(frozen=True)
class ScanError:
    """Represents a non-fatal error encountered for a nested path during scanning."""

    path: str
    error: str

    def to_dict(self) -> dict[str, str]:
        """Convert scan error information to a JSON-serializable dictionary."""
        return {
            "path": self.path,
            "error": self.error,
        }


@dataclass
class ScanResult:
    """Summary and detailed inventory produced by scanning a repository.

    Note:
        ``total_folders`` counts non-ignored subdirectories inside
        ``repository_path`` and excludes the repository root directory itself.
    """

    repository_path: Path
    total_files: int
    total_folders: int
    language_counts: dict[str, int]
    extension_counts: dict[str, int] = field(default_factory=dict)
    files: list[FileInfo] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert the scan result to a JSON-serializable dictionary."""
        return {
            "repository_path": str(self.repository_path),
            "total_files": self.total_files,
            "total_folders": self.total_folders,
            "language_counts": dict(self.language_counts),
            "extension_counts": dict(self.extension_counts),
            "files": [file_info.to_dict() for file_info in self.files],
            "folders": list(self.folders),
            "errors": [scan_error.to_dict() for scan_error in self.errors],
        }


def _sort_counts(counter: Counter[str]) -> dict[str, int]:
    """Return counts ordered by descending frequency, then alphabetically."""
    return dict(sorted(counter.items(), key=lambda item: (-item[1], item[0])))


def _format_relative_path(path: Path, root: Path) -> str:
    """Return a POSIX-style path relative to ``root`` when possible."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


class RepositoryScanner:
    """Recursively scans a local repository and collects file/language statistics."""

    def __init__(self, ignored_dirs: Iterable[str] | None = None) -> None:
        """Initialize the scanner.

        Args:
            ignored_dirs: Directory names to skip entirely during traversal.
                Defaults to ``DEFAULT_IGNORED_DIRS`` (``.git``, ``.venv``,
                ``node_modules``, ``__pycache__``).
        """
        if ignored_dirs is None:
            self.ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS
        else:
            self.ignored_dirs = frozenset(ignored_dirs)

    def validate_path(self, repository_path: str | Path) -> Path:
        """Validate that ``repository_path`` is an accessible local directory."""
        if repository_path is None:
            raise InvalidRepositoryPathError("Repository path must not be None.")

        if isinstance(repository_path, str) and not repository_path.strip():
            raise InvalidRepositoryPathError("Repository path must not be empty.")

        try:
            resolved_path = Path(repository_path).expanduser().resolve()
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise InvalidRepositoryPathError(
                f"Invalid repository path '{repository_path}': {exc}"
            ) from exc

        try:
            exists = resolved_path.exists()
            is_directory = resolved_path.is_dir() if exists else False
        except PermissionError as exc:
            raise RepositoryPermissionError(
                f"Permission denied accessing repository path '{resolved_path}': {exc}"
            ) from exc
        except OSError as exc:
            raise RepositoryScanError(
                f"Unable to inspect repository path '{resolved_path}': {exc}"
            ) from exc

        if not exists:
            raise InvalidRepositoryPathError(
                f"Repository path does not exist: {resolved_path}"
            )

        if not is_directory:
            raise InvalidRepositoryPathError(
                f"Repository path is not a directory: {resolved_path}"
            )

        try:
            with os.scandir(resolved_path):
                pass
        except PermissionError as exc:
            raise RepositoryPermissionError(
                f"Permission denied reading repository directory '{resolved_path}': {exc}"
            ) from exc
        except OSError as exc:
            raise RepositoryScanError(
                f"Unable to read repository directory '{resolved_path}': {exc}"
            ) from exc

        return resolved_path

    def scan(self, repository_path: str | Path) -> ScanResult:
        """Recursively scan ``repository_path`` and return a :class:`ScanResult`."""
        root = self.validate_path(repository_path)

        files: list[FileInfo] = []
        folders: list[str] = []
        errors: list[ScanError] = []
        language_counter: Counter[str] = Counter()
        extension_counter: Counter[str] = Counter()

        def handle_walk_error(exc: OSError) -> None:
            error_path = Path(exc.filename) if exc.filename else root
            errors.append(
                ScanError(
                    path=_format_relative_path(error_path, root),
                    error=str(exc),
                )
            )

        for current_dir, dirnames, filenames in os.walk(
            root,
            topdown=True,
            onerror=handle_walk_error,
            followlinks=False,
        ):
            current_path = Path(current_dir)

            # Prune ignored directories in-place so os.walk never descends into them.
            dirnames[:] = sorted(
                dirname for dirname in dirnames if dirname not in self.ignored_dirs
            )

            for dirname in dirnames:
                folder_path = current_path / dirname
                folders.append(_format_relative_path(folder_path, root))

            for filename in sorted(filenames):
                file_path = current_path / filename
                relative_path = _format_relative_path(file_path, root)

                try:
                    # Use lstat() + S_ISREG() for Python 3.12 compatibility without following symlinks.
                    is_regular_file = stat.S_ISREG(file_path.lstat().st_mode)
                except OSError as exc:
                    errors.append(ScanError(path=relative_path, error=str(exc)))
                    continue

                if not is_regular_file:
                    continue

                extension = get_file_extension(file_path)
                language = detect_language(file_path)

                files.append(
                    FileInfo(
                        relative_path=relative_path,
                        name=filename,
                        extension=extension,
                        language=language,
                    )
                )
                language_counter[language] += 1
                extension_counter[extension] += 1

        files.sort(key=lambda info: info.relative_path)
        folders.sort()

        return ScanResult(
            repository_path=root,
            total_files=len(files),
            total_folders=len(folders),
            language_counts=_sort_counts(language_counter),
            extension_counts=_sort_counts(extension_counter),
            files=files,
            folders=folders,
            errors=errors,
        )


def scan_repository(
    repository_path: str | Path,
    ignored_dirs: Iterable[str] | None = None,
) -> ScanResult:
    """Convenience function to scan a local repository path."""
    scanner = RepositoryScanner(ignored_dirs=ignored_dirs)
    return scanner.scan(repository_path)
