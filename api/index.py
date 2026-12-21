"""Vercel Python serverless entrypoint re-exporting CodeDNA's FastAPI app."""

import os

# Prevent GitPython from raising ImportError at import time when the system
# `git` binary is absent on Vercel's Python serverless runtime.
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")

from app.main import app  # noqa: E402

__all__ = ["app"]
