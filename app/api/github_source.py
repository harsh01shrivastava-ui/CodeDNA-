"""Safe validation, temporary cloning, and cleanup for public GitHub HTTPS URLs."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit

from git import GitCommandError, Repo

CLONE_TIMEOUT_ENV_VAR = "CODEDNA_CLONE_TIMEOUT_SECONDS"
DEFAULT_CLONE_TIMEOUT_SECONDS = 120

_GITHUB_HOST = "github.com"
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_CREDENTIAL_URL_RE = re.compile(r"(https?://)[^/@\s]+@", re.IGNORECASE)
_SCHEME_OR_SCP_RE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*://|git@)", re.IGNORECASE)


class InvalidGitHubUrlError(Exception):
    """Raised when a remote URL is malformed, unsupported, or unsafe."""


class GitHubCloneError(Exception):
    """Raised when cloning a validated public GitHub repository fails."""

    def __init__(self, message: str, *, code: str = "GITHUB_CLONE_FAILED", status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class GitHubRepoSpec:
    """Validated and normalized coordinates for a public GitHub repository."""

    owner: str
    repo: str
    display_url: str
    clone_url: str


def is_remote_url_input(raw_input: str) -> bool:
    """Return True if ``raw_input`` looks like a remote URL or SCP-style Git target."""
    stripped = raw_input.strip()
    return bool(_SCHEME_OR_SCP_RE.match(stripped))


def _sanitize_error_message(message: str) -> str:
    """Scrub embedded credentials from Git error output before exposing it."""
    return _CREDENTIAL_URL_RE.sub(r"\1***@", message).strip()


def _parse_clone_timeout(timeout_seconds: int | None) -> int:
    if timeout_seconds is not None:
        return max(10, int(timeout_seconds))
    raw = os.getenv(CLONE_TIMEOUT_ENV_VAR, "").strip()
    if not raw:
        return DEFAULT_CLONE_TIMEOUT_SECONDS
    try:
        parsed = int(raw)
    except ValueError:
        return DEFAULT_CLONE_TIMEOUT_SECONDS
    return max(10, parsed)


def validate_github_url(raw_url: str) -> GitHubRepoSpec:
    """Validate and normalize a public GitHub HTTPS repository URL.

    Accepted forms:
      - ``https://github.com/<owner>/<repository>``
      - ``https://github.com/<owner>/<repository>.git``
      - Optional single trailing slash (e.g. ``https://github.com/owner/repo/``)

    Rejected forms include non-HTTPS schemes, non-``github.com`` hosts,
    embedded credentials, custom ports, query strings, fragments, extra path
    segments, whitespace, backslashes, and path traversal sequences.
    """
    if not isinstance(raw_url, str):
        raise InvalidGitHubUrlError("GitHub repository URL must be a string.")

    url = raw_url.strip()
    if not url:
        raise InvalidGitHubUrlError("GitHub repository URL must not be empty.")

    if url.startswith("-"):
        raise InvalidGitHubUrlError("GitHub repository URL must not start with '-'.")

    if any(ch.isspace() or ord(ch) < 32 for ch in url) or "\\" in url:
        raise InvalidGitHubUrlError(
            "GitHub repository URL contains invalid whitespace, control characters, or backslashes."
        )

    parsed = urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise InvalidGitHubUrlError(
            "Only HTTPS GitHub URLs are allowed (e.g. https://github.com/owner/repository)."
        )

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise InvalidGitHubUrlError(
            "Embedded credentials are not allowed in GitHub repository URLs."
        )

    hostname = (parsed.hostname or "").lower()
    if hostname != _GITHUB_HOST:
        raise InvalidGitHubUrlError(
            f"Only repositories hosted on github.com are supported (got '{hostname or 'unknown'}')."
        )

    try:
        port = parsed.port
    except ValueError as exc:
        raise InvalidGitHubUrlError("GitHub repository URL has an invalid port.") from exc

    if port is not None and port != 443:
        raise InvalidGitHubUrlError(
            "Custom ports are not allowed in GitHub repository URLs."
        )

    if parsed.query or parsed.fragment:
        raise InvalidGitHubUrlError(
            "GitHub repository URLs must not include query parameters or fragments."
        )

    # Reject empty interior segments or unsafe traversal segments before stripping.
    raw_path = parsed.path
    if not raw_path.startswith("/") or "//" in raw_path:
        raise InvalidGitHubUrlError(
            "Invalid GitHub repository path. Expected https://github.com/owner/repository."
        )

    trimmed_path = raw_path.strip("/")
    segments = trimmed_path.split("/")
    if len(segments) != 2:
        raise InvalidGitHubUrlError(
            "GitHub URL must point to a repository root: https://github.com/owner/repository."
        )

    owner, raw_repo = segments
    if owner in {".", ".."} or raw_repo in {".", ".."}:
        raise InvalidGitHubUrlError("Path traversal segments are not allowed in GitHub URLs.")

    repo = raw_repo[:-4] if raw_repo.endswith(".git") else raw_repo
    if not repo or repo in {".", ".."} or ".." in repo:
        raise InvalidGitHubUrlError(
            f"Invalid GitHub repository name '{raw_repo}'."
        )

    if not _OWNER_RE.match(owner):
        raise InvalidGitHubUrlError(f"Invalid GitHub owner name '{owner}'.")

    if not _REPO_RE.match(repo):
        raise InvalidGitHubUrlError(f"Invalid GitHub repository name '{repo}'.")

    display_url = f"https://github.com/{owner}/{repo}"
    clone_url = f"{display_url}.git"
    return GitHubRepoSpec(
        owner=owner,
        repo=repo,
        display_url=display_url,
        clone_url=clone_url,
    )


def _classify_clone_error(exc: GitCommandError, spec: GitHubRepoSpec) -> GitHubCloneError:
    raw_message = _sanitize_error_message(str(exc))
    lowered = raw_message.lower()

    if (
        "repository not found" in lowered
        or "not found" in lowered
        or "could not read username" in lowered
        or "authentication failed" in lowered
        or "terminal prompts disabled" in lowered
    ):
        return GitHubCloneError(
            (
                f"GitHub repository '{spec.display_url}' was not found or is private. "
                "CodeDNA currently supports public GitHub repositories only."
            ),
            code="GITHUB_REPOSITORY_NOT_FOUND",
            status_code=404,
        )

    if "could not resolve host" in lowered or "failed to connect" in lowered or "network" in lowered:
        return GitHubCloneError(
            f"Network error while cloning '{spec.display_url}'. Check internet access and try again.",
            code="GITHUB_NETWORK_ERROR",
            status_code=502,
        )

    if "operation too slow" in lowered or "timed out" in lowered or "timeout" in lowered:
        return GitHubCloneError(
            f"Cloning '{spec.display_url}' timed out. The repository may be too large or the connection too slow.",
            code="GITHUB_CLONE_TIMEOUT",
            status_code=504,
        )

    return GitHubCloneError(
        f"Failed to clone GitHub repository '{spec.display_url}': {raw_message}",
        code="GITHUB_CLONE_FAILED",
        status_code=502,
    )


def _build_safe_git_env(timeout_seconds: int) -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ASKPASS"] = ""
    env["GIT_HTTP_LOW_SPEED_LIMIT"] = "1000"
    env["GIT_HTTP_LOW_SPEED_TIME"] = str(timeout_seconds)
    # Prevent ambient GitHub tokens from being forwarded unexpectedly.
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    return env


def _cleanup_temp_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


@contextmanager
def cloned_github_repository(
    raw_url: str,
    *,
    timeout_seconds: int | None = None,
) -> Iterator[tuple[GitHubRepoSpec, Path]]:
    """Validate and full-clone a public GitHub repo into an isolated temp directory.

    Performs a full clone (no ``--depth``) so Git Evolution can analyze commit
    history. Guarantees temporary directory removal when the context exits,
    including on analysis or clone failures.
    """
    spec = validate_github_url(raw_url)
    timeout = _parse_clone_timeout(timeout_seconds)
    temp_root = Path(tempfile.mkdtemp(prefix="codedna_gh_")).resolve()
    clone_dir = temp_root / spec.repo

    try:
        try:
            repo = Repo.clone_from(
                spec.clone_url,
                clone_dir,
                env=_build_safe_git_env(timeout),
                allow_unsafe_protocols=False,
                allow_unsafe_options=False,
            )
        except GitCommandError as exc:
            raise _classify_clone_error(exc, spec) from exc
        except OSError as exc:
            raise GitHubCloneError(
                f"System error while cloning '{spec.display_url}': {_sanitize_error_message(str(exc))}",
                code="GITHUB_CLONE_FAILED",
                status_code=502,
            ) from exc

        try:
            yield spec, clone_dir
        finally:
            try:
                repo.close()
            except Exception:
                pass
    finally:
        _cleanup_temp_dir(temp_root)
