"""Constants and helpers for ignored directories and language detection."""

from __future__ import annotations

from pathlib import Path

DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
    }
)

UNKNOWN_LANGUAGE = "Unknown"

LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hh": "C++",
    ".hpp": "C++",
    ".hxx": "C++",
    ".cs": "C#",
    ".css": "CSS",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".go": "Go",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".hcl": "HCL",
    ".hs": "Haskell",
    ".htm": "HTML",
    ".html": "HTML",
    ".ini": "INI",
    ".java": "Java",
    ".cjs": "JavaScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".json": "JSON",
    ".jsonc": "JSON",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".less": "Less",
    ".lua": "Lua",
    ".md": "Markdown",
    ".markdown": "Markdown",
    ".php": "PHP",
    ".ps1": "PowerShell",
    ".proto": "Protobuf",
    ".py": "Python",
    ".pyi": "Python",
    ".pyw": "Python",
    ".r": "R",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".sass": "Sass",
    ".scala": "Scala",
    ".scss": "SCSS",
    ".bash": "Shell",
    ".sh": "Shell",
    ".zsh": "Shell",
    ".sql": "SQL",
    ".svelte": "Svelte",
    ".swift": "Swift",
    ".tf": "Terraform",
    ".toml": "TOML",
    ".cts": "TypeScript",
    ".mts": "TypeScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".txt": "Text",
    ".vue": "Vue",
    ".xml": "XML",
    ".yaml": "YAML",
    ".yml": "YAML",
}

LANGUAGE_BY_FILENAME: dict[str, str] = {
    "containerfile": "Dockerfile",
    "dockerfile": "Dockerfile",
    "gemfile": "Ruby",
    "gnumakefile": "Makefile",
    "jenkinsfile": "Groovy",
    "makefile": "Makefile",
    "procfile": "Procfile",
    "rakefile": "Ruby",
    "vagrantfile": "Ruby",
}


def get_file_extension(file_path: str | Path) -> str:
    """Return the normalized lowercase file extension (e.g. ``'.py'`` or ``''``)."""
    return Path(file_path).suffix.lower()


def detect_language(file_path: str | Path) -> str:
    """Detect the programming or markup language for a given file path.

    Checks the normalized file extension first, then falls back to known
    extensionless filenames (such as ``Dockerfile`` and ``Makefile``).
    Returns ``"Unknown"`` if the language cannot be determined.
    """
    path = Path(file_path)
    extension = path.suffix.lower()
    if extension:
        return LANGUAGE_BY_EXTENSION.get(extension, UNKNOWN_LANGUAGE)

    return LANGUAGE_BY_FILENAME.get(path.name.lower(), UNKNOWN_LANGUAGE)
