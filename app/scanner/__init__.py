"""Repository scanner package for CodeDNA."""

from .language_map import (
    DEFAULT_IGNORED_DIRS,
    LANGUAGE_BY_EXTENSION,
    LANGUAGE_BY_FILENAME,
    UNKNOWN_LANGUAGE,
    detect_language,
    get_file_extension,
)
from .repository_scanner import (
    FileInfo,
    InvalidRepositoryPathError,
    RepositoryPermissionError,
    RepositoryScanError,
    RepositoryScanner,
    ScanError,
    ScanResult,
    scan_repository,
)

__all__ = [
    "DEFAULT_IGNORED_DIRS",
    "FileInfo",
    "InvalidRepositoryPathError",
    "LANGUAGE_BY_EXTENSION",
    "LANGUAGE_BY_FILENAME",
    "RepositoryPermissionError",
    "RepositoryScanError",
    "RepositoryScanner",
    "ScanError",
    "ScanResult",
    "UNKNOWN_LANGUAGE",
    "detect_language",
    "get_file_extension",
    "scan_repository",
]
