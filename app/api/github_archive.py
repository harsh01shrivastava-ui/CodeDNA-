"""Serverless-safe GitHub tarball fetcher, safe extractor, and REST API evolution fallback."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import statistics
import tarfile
import tempfile
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.evolution import (
    DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
    DEFAULT_HOTSPOT_MIN_COMMITS,
    DEFAULT_HOTSPOT_STD_MULTIPLIER,
    DEFAULT_TOP_N_FILES,
)

from .github_source import GitHubCloneError, GitHubRepoSpec, validate_github_url

DEFAULT_MAX_ARCHIVE_BYTES = 25 * 1024 * 1024  # 25 MB compressed
DEFAULT_MAX_EXTRACTED_BYTES = 100 * 1024 * 1024  # 100 MB uncompressed
DEFAULT_MAX_EXTRACTED_FILES = 5000
DEFAULT_MAX_SINGLE_FILE_BYTES = 5 * 1024 * 1024  # 5 MB per file
DEFAULT_EXECUTION_BUDGET_SECONDS = 45.0
DEFAULT_API_MAX_COMMITS = 50
DEFAULT_API_DETAIL_COMMITS_WITH_TOKEN = 15

_ALLOWED_REDIRECT_SUFFIXES = ("github.com", "githubusercontent.com")
_TOKEN_SCRUB_RE = re.compile(
    r"(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|Bearer\s+\S+)",
    re.IGNORECASE,
)
_USER_AGENT = "CodeDNA-Serverless/1.0"
_STREAM_CHUNK_BYTES = 64 * 1024

SERVERLESS_EVOLUTION_LIMITATIONS: tuple[str, ...] = (
    "Running in GitHub REST API mode (native git binary unavailable or serverless mode enabled).",
    "Commit history is capped per request to respect serverless execution budgets and GitHub API rate limits.",
    "Per-commit line additions, deletions, and hotspot churn require additional API calls and are only fetched for a limited subset of recent commits when GITHUB_TOKEN is configured.",
    "Contributors are grouped by lowercased email (falling back to author name); multiple emails for the same person are counted separately.",
    "Daily timeline buckets are aggregated in UTC.",
)


@dataclass(frozen=True)
class ArchiveLimits:
    """Resource and safety limits enforced during GitHub archive processing."""

    max_archive_bytes: int = DEFAULT_MAX_ARCHIVE_BYTES
    max_extracted_bytes: int = DEFAULT_MAX_EXTRACTED_BYTES
    max_extracted_files: int = DEFAULT_MAX_EXTRACTED_FILES
    max_single_file_bytes: int = DEFAULT_MAX_SINGLE_FILE_BYTES
    execution_budget_seconds: float = DEFAULT_EXECUTION_BUDGET_SECONDS
    api_max_commits: int = DEFAULT_API_MAX_COMMITS
    api_detail_commits: int = 0

    @classmethod
    def from_env(cls) -> ArchiveLimits:
        """Load limits from optional environment variables with safe defaults."""
        has_token = bool(_get_server_github_token())

        def read_int(name: str, default: int, minimum: int = 1) -> int:
            raw = os.getenv(name, "").strip()
            if not raw:
                return default
            try:
                return max(minimum, int(raw))
            except ValueError:
                return default

        def read_float(name: str, default: float, minimum: float = 5.0) -> float:
            raw = os.getenv(name, "").strip()
            if not raw:
                return default
            try:
                return max(minimum, float(raw))
            except ValueError:
                return default

        default_detail = (
            DEFAULT_API_DETAIL_COMMITS_WITH_TOKEN if has_token else 0
        )
        return cls(
            max_archive_bytes=read_int("CODEDNA_MAX_ARCHIVE_BYTES", DEFAULT_MAX_ARCHIVE_BYTES),
            max_extracted_bytes=read_int("CODEDNA_MAX_EXTRACTED_BYTES", DEFAULT_MAX_EXTRACTED_BYTES),
            max_extracted_files=read_int("CODEDNA_MAX_EXTRACTED_FILES", DEFAULT_MAX_EXTRACTED_FILES),
            max_single_file_bytes=read_int("CODEDNA_MAX_SINGLE_FILE_BYTES", DEFAULT_MAX_SINGLE_FILE_BYTES),
            execution_budget_seconds=read_float(
                "CODEDNA_EXECUTION_BUDGET_SECONDS", DEFAULT_EXECUTION_BUDGET_SECONDS
            ),
            api_max_commits=read_int("CODEDNA_GITHUB_API_MAX_COMMITS", DEFAULT_API_MAX_COMMITS),
            api_detail_commits=read_int(
                "CODEDNA_GITHUB_API_DETAIL_COMMITS", default_detail, minimum=0
            ),
        )


def _get_server_github_token() -> str | None:
    token = (os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or "").strip()
    return token or None


def _scrub_secrets(message: str) -> str:
    return _TOKEN_SCRUB_RE.sub("***", message).strip()


def _remaining_seconds(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise GitHubCloneError(
            "Analysis exceeded the serverless execution time budget.",
            code="GITHUB_CLONE_TIMEOUT",
            status_code=504,
        )
    return remaining


class _SafeGitHubRedirectHandler(HTTPRedirectHandler):
    """Allow redirects only to HTTPS hosts under github.com or githubusercontent.com."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urlsplit(newurl)
        host = (parsed.hostname or "").lower()
        allowed_host = any(
            host == suffix or host.endswith(f".{suffix}")
            for suffix in _ALLOWED_REDIRECT_SUFFIXES
        )
        if parsed.scheme.lower() != "https" or not allowed_host:
            raise GitHubCloneError(
                "GitHub returned an unexpected redirect target.",
                code="GITHUB_UNSAFE_REDIRECT",
                status_code=502,
            )
        # Never forward Authorization headers to third-party/codeload redirect hosts.
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and host != "api.github.com":
            redirected.remove_header("Authorization")
        return redirected


def _build_github_request(url: str, *, accept: str) -> Request:
    headers = {
        "Accept": accept,
        "User-Agent": _USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = _get_server_github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return Request(url, headers=headers, method="GET")


def _open_url(request: Request, timeout: float):
    opener = build_opener(_SafeGitHubRedirectHandler())
    return opener.open(request, timeout=min(30.0, max(1.0, timeout)))


def _download_tarball(
    spec: GitHubRepoSpec,
    archive_path: Path,
    limits: ArchiveLimits,
    deadline: float,
) -> None:
    url = f"https://api.github.com/repos/{spec.owner}/{spec.repo}/tarball"
    request = _build_github_request(url, accept="application/vnd.github+json")
    bytes_written = 0

    try:
        with _open_url(request, timeout=_remaining_seconds(deadline)) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit():
                if int(content_length) > limits.max_archive_bytes:
                    raise GitHubCloneError(
                        (
                            f"Repository archive exceeds the maximum allowed size "
                            f"({limits.max_archive_bytes // (1024 * 1024)} MB)."
                        ),
                        code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                        status_code=413,
                    )

            with archive_path.open("wb") as handle:
                while True:
                    _remaining_seconds(deadline)
                    chunk = response.read(_STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    bytes_written += len(chunk)
                    if bytes_written > limits.max_archive_bytes:
                        raise GitHubCloneError(
                            (
                                f"Repository archive exceeds the maximum allowed size "
                                f"({limits.max_archive_bytes // (1024 * 1024)} MB)."
                            ),
                            code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                            status_code=413,
                        )
                    handle.write(chunk)
    except GitHubCloneError:
        raise
    except HTTPError as exc:
        if exc.code == 404:
            raise GitHubCloneError(
                (
                    f"GitHub repository '{spec.display_url}' was not found or is private. "
                    "CodeDNA currently supports public GitHub repositories only."
                ),
                code="GITHUB_REPOSITORY_NOT_FOUND",
                status_code=404,
            ) from exc
        if exc.code in (403, 429):
            raise GitHubCloneError(
                "GitHub API rate limit exceeded while downloading the repository archive. "
                "Try again later or configure GITHUB_TOKEN on the server.",
                code="GITHUB_RATE_LIMITED",
                status_code=429,
            ) from exc
        raise GitHubCloneError(
            f"GitHub returned HTTP {exc.code} while downloading '{spec.display_url}'.",
            code="GITHUB_CLONE_FAILED",
            status_code=502,
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        reason = _scrub_secrets(str(exc))
        if "timed out" in reason.lower() or isinstance(exc, TimeoutError):
            raise GitHubCloneError(
                f"Downloading '{spec.display_url}' timed out.",
                code="GITHUB_CLONE_TIMEOUT",
                status_code=504,
            ) from exc
        raise GitHubCloneError(
            f"Network error while downloading '{spec.display_url}'. Check internet access and try again.",
            code="GITHUB_NETWORK_ERROR",
            status_code=502,
        ) from exc


def _normalize_member_relative_path(raw_name: str) -> PurePosixPath | None:
    """Validate a tar member name and strip GitHub's single top-level wrapper folder."""
    if not raw_name or "\x00" in raw_name or "\\" in raw_name:
        raise GitHubCloneError(
            "Repository archive contains an unsafe file path.",
            code="ARCHIVE_UNSAFE_PATH",
            status_code=400,
        )

    if raw_name.startswith("/"):
        raise GitHubCloneError(
            "Repository archive contains an absolute path.",
            code="ARCHIVE_UNSAFE_PATH",
            status_code=400,
        )

    parts = [part for part in raw_name.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise GitHubCloneError(
            "Repository archive contains path traversal segments.",
            code="ARCHIVE_UNSAFE_PATH",
            status_code=400,
        )

    # GitHub tarballs wrap contents inside a single `<owner>-<repo>-<sha>/` folder.
    if len(parts) <= 1:
        return None

    return PurePosixPath(*parts[1:])


def safe_extract_tarball(
    archive_path: Path,
    destination: Path,
    *,
    limits: ArchiveLimits | None = None,
    deadline: float | None = None,
) -> dict[str, int]:
    """Safely extract a gzipped GitHub tarball into ``destination``.

    Protections:
      - Rejects absolute paths, backslashes, null bytes, and ``..`` traversal.
      - Rejects (never extracts) symlinks, hardlinks, FIFOs, and device nodes.
      - Enforces max file count, max single-file size, and max total extracted bytes.
      - Verifies every resolved target path stays inside ``destination``.
    """
    effective_limits = limits or ArchiveLimits()
    effective_deadline = (
        deadline
        if deadline is not None
        else time.monotonic() + effective_limits.execution_budget_seconds
    )

    dest_root = destination.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    extracted_files = 0
    extracted_bytes = 0
    skipped_links = 0

    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            for member in archive:
                _remaining_seconds(effective_deadline)

                # Validate path safety before checking type so traversal always fails loudly.
                rel_path = _normalize_member_relative_path(member.name)

                # Explicitly reject/skip symlinks, hardlinks, devices, and FIFOs.
                if (
                    member.issym()
                    or member.islnk()
                    or member.ischr()
                    or member.isblk()
                    or member.isfifo()
                ):
                    skipped_links += 1
                    continue

                if rel_path is None:
                    continue

                target_path = (dest_root / Path(*rel_path.parts)).resolve()
                if not target_path.is_relative_to(dest_root):
                    raise GitHubCloneError(
                        "Repository archive attempted to extract outside the target directory.",
                        code="ARCHIVE_UNSAFE_PATH",
                        status_code=400,
                    )

                if member.isdir():
                    target_path.mkdir(parents=True, exist_ok=True)
                    continue

                if not member.isfile():
                    skipped_links += 1
                    continue

                extracted_files += 1
                if extracted_files > effective_limits.max_extracted_files:
                    raise GitHubCloneError(
                        (
                            f"Repository exceeds the maximum extracted file limit "
                            f"({effective_limits.max_extracted_files} files)."
                        ),
                        code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                        status_code=413,
                    )

                if member.size > effective_limits.max_single_file_bytes:
                    raise GitHubCloneError(
                        (
                            f"Repository contains a file exceeding the maximum allowed size "
                            f"({effective_limits.max_single_file_bytes // (1024 * 1024)} MB)."
                        ),
                        code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                        status_code=413,
                    )

                source_stream = archive.extractfile(member)
                if source_stream is None:
                    continue

                target_path.parent.mkdir(parents=True, exist_ok=True)
                file_bytes = 0
                with source_stream, target_path.open("wb") as out_file:
                    while True:
                        _remaining_seconds(effective_deadline)
                        chunk = source_stream.read(_STREAM_CHUNK_BYTES)
                        if not chunk:
                            break
                        file_bytes += len(chunk)
                        extracted_bytes += len(chunk)
                        if file_bytes > effective_limits.max_single_file_bytes:
                            raise GitHubCloneError(
                                (
                                    f"Repository contains a file exceeding the maximum allowed size "
                                    f"({effective_limits.max_single_file_bytes // (1024 * 1024)} MB)."
                                ),
                                code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                                status_code=413,
                            )
                        if extracted_bytes > effective_limits.max_extracted_bytes:
                            raise GitHubCloneError(
                                (
                                    f"Extracted repository exceeds the maximum allowed size "
                                    f"({effective_limits.max_extracted_bytes // (1024 * 1024)} MB)."
                                ),
                                code="GITHUB_ARCHIVE_LIMIT_EXCEEDED",
                                status_code=413,
                            )
                        out_file.write(chunk)
    except GitHubCloneError:
        raise
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise GitHubCloneError(
            f"Failed to read or extract repository archive: {_scrub_secrets(str(exc))}",
            code="GITHUB_ARCHIVE_CORRUPT",
            status_code=502,
        ) from exc

    return {
        "extracted_files": extracted_files,
        "extracted_bytes": extracted_bytes,
        "skipped_links": skipped_links,
    }


def _cleanup_temp_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


@contextmanager
def downloaded_github_archive(
    raw_url: str,
    *,
    limits: ArchiveLimits | None = None,
) -> Iterator[tuple[GitHubRepoSpec, Path, float]]:
    """Validate, download, safely extract a GitHub tarball, and always clean up ``/tmp``."""
    spec = validate_github_url(raw_url)
    effective_limits = limits or ArchiveLimits.from_env()
    deadline = time.monotonic() + effective_limits.execution_budget_seconds
    temp_root = Path(tempfile.mkdtemp(prefix="codedna_gh_")).resolve()
    archive_path = temp_root / "repo.tar.gz"
    extract_dir = temp_root / spec.repo

    try:
        _download_tarball(spec, archive_path, effective_limits, deadline)
        safe_extract_tarball(
            archive_path, extract_dir, limits=effective_limits, deadline=deadline
        )
        # Remove compressed archive immediately to free /tmp space during analysis.
        archive_path.unlink(missing_ok=True)
        yield spec, extract_dir, deadline
    finally:
        _cleanup_temp_dir(temp_root)


def _fetch_json(url: str, deadline: float) -> Any:
    request = _build_github_request(url, accept="application/vnd.github+json")
    with _open_url(request, timeout=_remaining_seconds(deadline)) as response:
        raw = response.read(5 * 1024 * 1024)
        return json.loads(raw.decode("utf-8"))


def _contributor_key(name: str, email: str) -> str:
    normalized_email = email.strip().lower()
    if normalized_email:
        return f"email:{normalized_email}"
    return f"name:{name.strip().lower()}"


def _empty_evolution_report(
    display_url: str,
    rev: str,
    status: str,
    error_type: str,
    message: str,
    hotspot_min_commits: int,
    hotspot_frequency_threshold: float,
    hotspot_std_multiplier: float,
) -> dict[str, Any]:
    return {
        "repository_path": display_url,
        "status": status,
        "rev": rev,
        "total_commits": 0,
        "total_files_seen": 0,
        "total_additions": 0,
        "total_deletions": 0,
        "total_churn": 0,
        "hotspot_settings": {
            "min_commits": hotspot_min_commits,
            "frequency_threshold": hotspot_frequency_threshold,
            "std_multiplier": hotspot_std_multiplier,
            "statistical_threshold": None,
        },
        "commits": [],
        "most_modified_files": [],
        "file_metrics": [],
        "contributors": [],
        "timeline": [],
        "hotspots": [],
        "limitations": list(SERVERLESS_EVOLUTION_LIMITATIONS),
        "error": {"type": error_type, "message": message},
    }


@dataclass
class _ApiFileAcc:
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    authors: set[str] = field(default_factory=set)
    first_modified: str = ""
    last_modified: str = ""


@dataclass
class _ApiContributorAcc:
    name: str
    email: str
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    files: set[str] = field(default_factory=set)
    first_commit: str = ""
    last_commit: str = ""


@dataclass
class _ApiTimelineAcc:
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    contributors: set[str] = field(default_factory=set)
    files: set[str] = field(default_factory=set)


def fetch_github_evolution(
    spec: GitHubRepoSpec,
    *,
    rev: str = "HEAD",
    top_n_files: int = DEFAULT_TOP_N_FILES,
    hotspot_min_commits: int = DEFAULT_HOTSPOT_MIN_COMMITS,
    hotspot_frequency_threshold: float = DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
    hotspot_std_multiplier: float = DEFAULT_HOTSPOT_STD_MULTIPLIER,
    max_commits: int | None = None,
    limits: ArchiveLimits | None = None,
    deadline: float | None = None,
) -> dict[str, Any]:
    """Fetch commit evolution via GitHub REST API matching ``GitEvolutionReport.to_dict()``."""
    effective_limits = limits or ArchiveLimits.from_env()
    effective_deadline = (
        deadline
        if deadline is not None
        else time.monotonic() + effective_limits.execution_budget_seconds
    )

    per_page = min(100, effective_limits.api_max_commits)
    if max_commits is not None:
        per_page = min(per_page, max(1, max_commits))

    params: dict[str, str | int] = {"per_page": per_page}
    if rev and rev != "HEAD":
        params["sha"] = rev

    commits_url = (
        f"https://api.github.com/repos/{spec.owner}/{spec.repo}/commits?"
        f"{urlencode(params)}"
    )

    try:
        raw_commits = _fetch_json(commits_url, effective_deadline)
    except HTTPError as exc:
        if exc.code in (404, 409):
            return _empty_evolution_report(
                spec.display_url,
                rev,
                "no_history",
                "NoGitHistory",
                f"No commit history available for revision '{rev}' on GitHub.",
                hotspot_min_commits,
                hotspot_frequency_threshold,
                hotspot_std_multiplier,
            )
        if exc.code in (403, 429):
            return _empty_evolution_report(
                spec.display_url,
                rev,
                "error",
                "GitHubRateLimited",
                "GitHub API rate limit exceeded while fetching commit history.",
                hotspot_min_commits,
                hotspot_frequency_threshold,
                hotspot_std_multiplier,
            )
        return _empty_evolution_report(
            spec.display_url,
            rev,
            "error",
            "GitHubApiError",
            f"GitHub API returned HTTP {exc.code} while fetching commit history.",
            hotspot_min_commits,
            hotspot_frequency_threshold,
            hotspot_std_multiplier,
        )
    except (URLError, TimeoutError, OSError, ValueError, GitHubCloneError) as exc:
        return _empty_evolution_report(
            spec.display_url,
            rev,
            "error",
            type(exc).__name__,
            _scrub_secrets(str(exc)),
            hotspot_min_commits,
            hotspot_frequency_threshold,
            hotspot_std_multiplier,
        )

    if not isinstance(raw_commits, list) or not raw_commits:
        return _empty_evolution_report(
            spec.display_url,
            rev,
            "no_history",
            "NoGitHistory",
            f"No commits found for revision '{rev}'.",
            hotspot_min_commits,
            hotspot_frequency_threshold,
            hotspot_std_multiplier,
        )

    # Sort oldest-first for consistent timeline ordering.
    parsed_entries: list[tuple[datetime, dict[str, Any]]] = []
    for entry in raw_commits:
        commit_obj = entry.get("commit", {})
        author_obj = commit_obj.get("author") or commit_obj.get("committer") or {}
        raw_date = author_obj.get("date") or ""
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).astimezone(
                timezone.utc
            )
        except ValueError:
            dt = datetime.now(timezone.utc)
        parsed_entries.append((dt, entry))

    parsed_entries.sort(key=lambda pair: (pair[0], pair[1].get("sha", "")))

    # Optionally fetch per-commit file stats for the most recent subset when allowed.
    detail_map: dict[str, dict[str, Any]] = {}
    detail_cap = min(effective_limits.api_detail_commits, len(parsed_entries))
    if detail_cap > 0:
        for _, entry in reversed(parsed_entries[-detail_cap:]):
            sha = str(entry.get("sha", ""))
            if not sha:
                continue
            try:
                _remaining_seconds(effective_deadline)
                detail_url = f"https://api.github.com/repos/{spec.owner}/{spec.repo}/commits/{sha}"
                detail_map[sha] = _fetch_json(detail_url, effective_deadline)
            except Exception:
                # Stop fetching extra details on rate limit or budget pressure.
                break

    commits: list[dict[str, Any]] = []
    file_acc: dict[str, _ApiFileAcc] = defaultdict(_ApiFileAcc)
    contributor_acc: dict[str, _ApiContributorAcc] = {}
    timeline_acc: dict[str, _ApiTimelineAcc] = defaultdict(_ApiTimelineAcc)
    total_additions = 0
    total_deletions = 0

    for dt, entry in parsed_entries:
        sha = str(entry.get("sha", ""))
        commit_obj = entry.get("commit", {})
        author_obj = commit_obj.get("author") or {}
        gh_author = entry.get("author") or {}
        author_name = (
            str(author_obj.get("name") or gh_author.get("login") or "Unknown").strip()
            or "Unknown"
        )
        author_email = str(author_obj.get("email") or "").strip()
        author_id = _contributor_key(author_name, author_email)

        message = str(commit_obj.get("message") or "").strip()
        summary = message.splitlines()[0].strip() if message else ""
        timestamp_iso = dt.isoformat()
        date_key = dt.strftime("%Y-%m-%d")
        is_merge = len(entry.get("parents") or []) > 1

        detail = detail_map.get(sha)
        stats = detail.get("stats", {}) if isinstance(detail, dict) else {}
        files_list = detail.get("files", []) if isinstance(detail, dict) else []

        commit_additions = int(stats.get("additions", 0))
        commit_deletions = int(stats.get("deletions", 0))
        commit_total = commit_additions + commit_deletions
        total_additions += commit_additions
        total_deletions += commit_deletions

        commits.append(
            {
                "commit_hash": sha,
                "short_hash": sha[:7],
                "summary": summary,
                "message": message,
                "author_name": author_name,
                "author_email": author_email,
                "timestamp": timestamp_iso,
                "additions": commit_additions,
                "deletions": commit_deletions,
                "total_changes": commit_total,
                "files_changed": len(files_list),
                "is_merge": is_merge,
            }
        )

        contrib = contributor_acc.get(author_id)
        if contrib is None:
            contrib = _ApiContributorAcc(
                name=author_name,
                email=author_email,
                first_commit=timestamp_iso,
                last_commit=timestamp_iso,
            )
            contributor_acc[author_id] = contrib
        contrib.commit_count += 1
        contrib.additions += commit_additions
        contrib.deletions += commit_deletions
        contrib.last_commit = timestamp_iso

        tl = timeline_acc[date_key]
        tl.commit_count += 1
        tl.additions += commit_additions
        tl.deletions += commit_deletions
        tl.contributors.add(author_id)

        for file_entry in files_list:
            filename = str(file_entry.get("filename", "")).replace("\\", "/")
            if not filename:
                continue
            f_add = int(file_entry.get("additions", 0))
            f_del = int(file_entry.get("deletions", 0))
            facc = file_acc[filename]
            facc.commit_count += 1
            facc.additions += f_add
            facc.deletions += f_del
            facc.authors.add(author_id)
            if not facc.first_modified:
                facc.first_modified = timestamp_iso
            facc.last_modified = timestamp_iso
            contrib.files.add(filename)
            tl.files.add(filename)

    total_commits = len(commits)
    commit_counts = [acc.commit_count for acc in file_acc.values()]
    stat_threshold: float | None = None
    if len(commit_counts) >= 3:
        stat_threshold = round(
            statistics.mean(commit_counts)
            + hotspot_std_multiplier * statistics.pstdev(commit_counts),
            4,
        )

    file_metrics: list[dict[str, Any]] = []
    for file_path, acc in file_acc.items():
        freq = round(acc.commit_count / total_commits, 4)
        churn = acc.additions + acc.deletions
        meets_min = acc.commit_count >= hotspot_min_commits
        meets_freq = freq >= hotspot_frequency_threshold
        meets_outlier = stat_threshold is not None and acc.commit_count > stat_threshold
        file_metrics.append(
            {
                "file_path": file_path,
                "commit_count": acc.commit_count,
                "change_frequency": freq,
                "additions": acc.additions,
                "deletions": acc.deletions,
                "total_churn": churn,
                "net_lines": acc.additions - acc.deletions,
                "author_count": len(acc.authors),
                "first_modified": acc.first_modified,
                "last_modified": acc.last_modified,
                "is_hotspot": meets_min and (meets_freq or meets_outlier),
            }
        )

    file_metrics.sort(
        key=lambda item: (-item["commit_count"], -item["total_churn"], item["file_path"])
    )
    hotspots = [item for item in file_metrics if item["is_hotspot"]]

    contributors = [
        {
            "name": acc.name,
            "email": acc.email,
            "commit_count": acc.commit_count,
            "commit_share": round(acc.commit_count / total_commits, 4),
            "additions": acc.additions,
            "deletions": acc.deletions,
            "total_churn": acc.additions + acc.deletions,
            "files_touched": len(acc.files),
            "first_commit": acc.first_commit,
            "last_commit": acc.last_commit,
        }
        for acc in contributor_acc.values()
    ]
    contributors.sort(
        key=lambda item: (
            -item["commit_count"],
            -item["total_churn"],
            item["name"].lower(),
            item["email"].lower(),
        )
    )

    timeline = [
        {
            "date": date_key,
            "commit_count": acc.commit_count,
            "additions": acc.additions,
            "deletions": acc.deletions,
            "total_churn": acc.additions + acc.deletions,
            "active_contributors": len(acc.contributors),
            "files_changed": len(acc.files),
        }
        for date_key, acc in sorted(timeline_acc.items(), key=lambda pair: pair[0])
    ]

    return {
        "repository_path": spec.display_url,
        "status": "ok",
        "rev": rev,
        "total_commits": total_commits,
        "total_files_seen": len(file_metrics),
        "total_additions": total_additions,
        "total_deletions": total_deletions,
        "total_churn": total_additions + total_deletions,
        "hotspot_settings": {
            "min_commits": hotspot_min_commits,
            "frequency_threshold": hotspot_frequency_threshold,
            "std_multiplier": hotspot_std_multiplier,
            "statistical_threshold": stat_threshold,
        },
        "commits": commits,
        "most_modified_files": file_metrics[:top_n_files],
        "file_metrics": file_metrics,
        "contributors": contributors,
        "timeline": timeline,
        "hotspots": hotspots,
        "limitations": list(SERVERLESS_EVOLUTION_LIMITATIONS),
        "error": None,
    }
