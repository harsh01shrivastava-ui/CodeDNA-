"""Runtime environment detection for local vs. Vercel serverless execution."""

from __future__ import annotations

import os
import shutil
from typing import Literal

SERVERLESS_ENV_VAR = "CODEDNA_SERVERLESS_MODE"
_TRUTHY_VALUES = frozenset({"1", "true", "yes", "on"})

GitCloneMode = Literal["full_git", "github_api"]


def is_serverless_mode() -> bool:
    """Return True when running on Vercel or with ``CODEDNA_SERVERLESS_MODE`` enabled."""
    if os.getenv("VERCEL") == "1":
        return True
    raw = os.getenv(SERVERLESS_ENV_VAR, "").strip().lower()
    return raw in _TRUTHY_VALUES


def has_git_binary() -> bool:
    """Return True if a system ``git`` executable is available on ``PATH``."""
    return shutil.which("git") is not None


def should_use_github_archive() -> bool:
    """Return True when GitHub URLs should use tarball + REST API instead of ``git clone``."""
    return is_serverless_mode() or not has_git_binary()


def get_runtime_features() -> dict[str, bool | GitCloneMode]:
    """Return capability flags exposed via ``GET /health``."""
    serverless = is_serverless_mode()
    use_archive = should_use_github_archive()
    return {
        "background_jobs": not serverless,
        "local_paths": not serverless,
        "git_clone_mode": "github_api" if use_archive else "full_git",
    }
