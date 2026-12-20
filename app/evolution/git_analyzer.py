"""GitPython-based repository evolution and hotspot analyzer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import statistics
from typing import Any

import git
from git import GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo

DEFAULT_TOP_N_FILES = 10
DEFAULT_HOTSPOT_MIN_COMMITS = 3
DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD = 0.5
DEFAULT_HOTSPOT_STD_MULTIPLIER = 1.5

KNOWN_LIMITATIONS: tuple[str, ...] = (
    "Binary files report 0 additions and 0 deletions in Git numstat while still counting as modifications.",
    "Renamed or moved files are tracked using the path strings returned by commit.stats.files without merging history across old and new names.",
    "Merge commits use GitPython's default commit.stats behavior.",
    "Contributors are grouped by lowercased email (falling back to author name); multiple emails for the same person are counted separately.",
    "History is restricted to commits reachable from the selected revision (default HEAD) and optionally capped by max_commits.",
    "Daily timeline buckets are aggregated in UTC.",
)


@dataclass(frozen=True)
class GitAnalysisError:
    """Structured error information for invalid or unreadable Git repositories."""

    type: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Convert error information to a JSON-serializable dictionary."""
        return {
            "type": self.type,
            "message": self.message,
        }


@dataclass(frozen=True)
class CommitInfo:
    """Summary metadata and diff statistics for a single Git commit."""

    commit_hash: str
    short_hash: str
    summary: str
    message: str
    author_name: str
    author_email: str
    timestamp: str
    additions: int
    deletions: int
    total_changes: int
    files_changed: int
    is_merge: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert commit metadata to a JSON-serializable dictionary."""
        return {
            "commit_hash": self.commit_hash,
            "short_hash": self.short_hash,
            "summary": self.summary,
            "message": self.message,
            "author_name": self.author_name,
            "author_email": self.author_email,
            "timestamp": self.timestamp,
            "additions": self.additions,
            "deletions": self.deletions,
            "total_changes": self.total_changes,
            "files_changed": self.files_changed,
            "is_merge": self.is_merge,
        }


@dataclass(frozen=True)
class FileEvolutionMetrics:
    """Historical change statistics for a single file across commits."""

    file_path: str
    commit_count: int
    change_frequency: float
    additions: int
    deletions: int
    total_churn: int
    net_lines: int
    author_count: int
    first_modified: str
    last_modified: str
    is_hotspot: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert file evolution metrics to a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "commit_count": self.commit_count,
            "change_frequency": self.change_frequency,
            "additions": self.additions,
            "deletions": self.deletions,
            "total_churn": self.total_churn,
            "net_lines": self.net_lines,
            "author_count": self.author_count,
            "first_modified": self.first_modified,
            "last_modified": self.last_modified,
            "is_hotspot": self.is_hotspot,
        }


@dataclass(frozen=True)
class ContributorMetrics:
    """Activity summary for a single contributor."""

    name: str
    email: str
    commit_count: int
    commit_share: float
    additions: int
    deletions: int
    total_churn: int
    files_touched: int
    first_commit: str
    last_commit: str

    def to_dict(self) -> dict[str, Any]:
        """Convert contributor metrics to a JSON-serializable dictionary."""
        return {
            "name": self.name,
            "email": self.email,
            "commit_count": self.commit_count,
            "commit_share": self.commit_share,
            "additions": self.additions,
            "deletions": self.deletions,
            "total_churn": self.total_churn,
            "files_touched": self.files_touched,
            "first_commit": self.first_commit,
            "last_commit": self.last_commit,
        }


@dataclass(frozen=True)
class TimelineEntry:
    """Daily aggregated repository evolution snapshot (UTC)."""

    date: str
    commit_count: int
    additions: int
    deletions: int
    total_churn: int
    active_contributors: int
    files_changed: int

    def to_dict(self) -> dict[str, Any]:
        """Convert timeline entry to a JSON-serializable dictionary."""
        return {
            "date": self.date,
            "commit_count": self.commit_count,
            "additions": self.additions,
            "deletions": self.deletions,
            "total_churn": self.total_churn,
            "active_contributors": self.active_contributors,
            "files_changed": self.files_changed,
        }


@dataclass
class GitEvolutionReport:
    """Complete Git evolution analysis report for a repository."""

    repository_path: str
    status: str  # "ok", "no_history", "invalid_repository", or "error"
    rev: str
    total_commits: int = 0
    total_files_seen: int = 0
    total_additions: int = 0
    total_deletions: int = 0
    total_churn: int = 0
    hotspot_min_commits: int = DEFAULT_HOTSPOT_MIN_COMMITS
    hotspot_frequency_threshold: float = DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD
    hotspot_std_multiplier: float = DEFAULT_HOTSPOT_STD_MULTIPLIER
    hotspot_statistical_threshold: float | None = None
    commits: list[CommitInfo] = field(default_factory=list)
    most_modified_files: list[FileEvolutionMetrics] = field(default_factory=list)
    file_metrics: list[FileEvolutionMetrics] = field(default_factory=list)
    contributors: list[ContributorMetrics] = field(default_factory=list)
    timeline: list[TimelineEntry] = field(default_factory=list)
    hotspots: list[FileEvolutionMetrics] = field(default_factory=list)
    limitations: list[str] = field(default_factory=lambda: list(KNOWN_LIMITATIONS))
    error: GitAnalysisError | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert the evolution report to a JSON-serializable dictionary."""
        return {
            "repository_path": self.repository_path,
            "status": self.status,
            "rev": self.rev,
            "total_commits": self.total_commits,
            "total_files_seen": self.total_files_seen,
            "total_additions": self.total_additions,
            "total_deletions": self.total_deletions,
            "total_churn": self.total_churn,
            "hotspot_settings": {
                "min_commits": self.hotspot_min_commits,
                "frequency_threshold": self.hotspot_frequency_threshold,
                "std_multiplier": self.hotspot_std_multiplier,
                "statistical_threshold": self.hotspot_statistical_threshold,
            },
            "commits": [commit.to_dict() for commit in self.commits],
            "most_modified_files": [item.to_dict() for item in self.most_modified_files],
            "file_metrics": [item.to_dict() for item in self.file_metrics],
            "contributors": [item.to_dict() for item in self.contributors],
            "timeline": [entry.to_dict() for entry in self.timeline],
            "hotspots": [item.to_dict() for item in self.hotspots],
            "limitations": list(self.limitations),
            "error": self.error.to_dict() if self.error is not None else None,
        }


def _validate_positive_int(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}.")
    return value


def _validate_frequency_threshold(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"hotspot_frequency_threshold must be a number in (0, 1], got {value!r}."
        )
    numeric = float(value)
    if not (0.0 < numeric <= 1.0):
        raise ValueError(
            f"hotspot_frequency_threshold must be in (0, 1], got {value!r}."
        )
    return numeric


def _validate_std_multiplier(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"hotspot_std_multiplier must be a non-negative number, got {value!r}."
        )
    numeric = float(value)
    if numeric < 0.0:
        raise ValueError(
            f"hotspot_std_multiplier must be non-negative, got {value!r}."
        )
    return numeric


def _normalize_git_path(file_path: Any) -> str:
    return str(file_path).replace("\\", "/")


def _contributor_key(name: str, email: str) -> str:
    normalized_email = email.strip().lower()
    if normalized_email:
        return f"email:{normalized_email}"
    return f"name:{name.strip().lower()}"


def _format_utc_timestamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _compute_statistical_hotspot_threshold(
    commit_counts: list[int],
    std_multiplier: float,
) -> float | None:
    if len(commit_counts) < 3:
        return None
    mean_value = statistics.mean(commit_counts)
    std_value = statistics.pstdev(commit_counts)
    return round(mean_value + std_multiplier * std_value, 4)


@dataclass
class _FileAccumulator:
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    authors: set[str] = field(default_factory=set)
    first_modified: str = ""
    last_modified: str = ""


@dataclass
class _ContributorAccumulator:
    name: str
    email: str
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    files: set[str] = field(default_factory=set)
    first_commit: str = ""
    last_commit: str = ""


@dataclass
class _TimelineAccumulator:
    commit_count: int = 0
    additions: int = 0
    deletions: int = 0
    contributors: set[str] = field(default_factory=set)
    files: set[str] = field(default_factory=set)


class GitEvolutionAnalyzer:
    """Extracts commit history, churn, contributors, timeline, and hotspots via GitPython."""

    def __init__(
        self,
        top_n_files: int = DEFAULT_TOP_N_FILES,
        hotspot_min_commits: int = DEFAULT_HOTSPOT_MIN_COMMITS,
        hotspot_frequency_threshold: float = DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
        hotspot_std_multiplier: float = DEFAULT_HOTSPOT_STD_MULTIPLIER,
        max_commits: int | None = None,
    ) -> None:
        """Initialize the Git evolution analyzer.

        Args:
            top_n_files: Maximum number of entries in ``most_modified_files``.
            hotspot_min_commits: Minimum commit count before a file can be
                flagged as a potential hotspot.
            hotspot_frequency_threshold: Fraction of total commits ``(0, 1]``
                above or equal to which a file is flagged as a hotspot.
            hotspot_std_multiplier: Standard deviation multiplier above the
                mean file commit count for statistical outlier hotspot detection
                (applied when at least 3 distinct files exist).
            max_commits: Optional cap on the number of reachable commits to
                inspect from ``rev`` (most recent first).
        """
        self.top_n_files = _validate_positive_int("top_n_files", top_n_files)
        self.hotspot_min_commits = _validate_positive_int(
            "hotspot_min_commits", hotspot_min_commits
        )
        self.hotspot_frequency_threshold = _validate_frequency_threshold(
            hotspot_frequency_threshold
        )
        self.hotspot_std_multiplier = _validate_std_multiplier(hotspot_std_multiplier)
        self.max_commits = (
            None
            if max_commits is None
            else _validate_positive_int("max_commits", max_commits)
        )

    def _error_report(
        self,
        repository_path: str,
        status: str,
        rev: str,
        error_type: str,
        message: str,
    ) -> GitEvolutionReport:
        return GitEvolutionReport(
            repository_path=repository_path,
            status=status,
            rev=rev,
            hotspot_min_commits=self.hotspot_min_commits,
            hotspot_frequency_threshold=self.hotspot_frequency_threshold,
            hotspot_std_multiplier=self.hotspot_std_multiplier,
            error=GitAnalysisError(type=error_type, message=message),
        )

    def analyze(
        self,
        repository_path: str | Path,
        rev: str = "HEAD",
    ) -> GitEvolutionReport:
        """Analyze Git history for ``repository_path`` starting from ``rev``."""
        if repository_path is None:
            return self._error_report(
                "",
                "invalid_repository",
                rev,
                "InvalidRepositoryPath",
                "Repository path must not be None.",
            )

        if isinstance(repository_path, str) and not repository_path.strip():
            return self._error_report(
                "",
                "invalid_repository",
                rev,
                "InvalidRepositoryPath",
                "Repository path must not be empty.",
            )

        try:
            resolved_path = Path(repository_path).expanduser().resolve()
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            return self._error_report(
                str(repository_path),
                "invalid_repository",
                rev,
                type(exc).__name__,
                f"Invalid repository path: {exc}",
            )

        display_path = str(resolved_path)

        try:
            exists = resolved_path.exists()
            is_dir = resolved_path.is_dir() if exists else False
        except OSError as exc:
            return self._error_report(
                display_path,
                "error",
                rev,
                type(exc).__name__,
                f"Unable to access repository path: {exc}",
            )

        if not exists:
            return self._error_report(
                display_path,
                "invalid_repository",
                rev,
                "InvalidRepositoryPath",
                f"Repository path does not exist: {display_path}",
            )

        if not is_dir:
            return self._error_report(
                display_path,
                "invalid_repository",
                rev,
                "InvalidRepositoryPath",
                f"Repository path is not a directory: {display_path}",
            )

        try:
            with Repo(resolved_path, search_parent_directories=False) as repo:
                return self._analyze_repo(repo, display_path, rev)
        except (InvalidGitRepositoryError, NoSuchPathError) as exc:
            return self._error_report(
                display_path,
                "invalid_repository",
                rev,
                type(exc).__name__,
                f"Not a valid Git repository: {exc}",
            )
        except GitCommandError as exc:
            return self._error_report(
                display_path,
                "error",
                rev,
                "GitCommandError",
                str(exc),
            )
        except OSError as exc:
            return self._error_report(
                display_path,
                "error",
                rev,
                type(exc).__name__,
                str(exc),
            )

    def _analyze_repo(
        self,
        repo: Repo,
        display_path: str,
        rev: str,
    ) -> GitEvolutionReport:
        if rev == "HEAD" and not repo.head.is_valid():
            return self._error_report(
                display_path,
                "no_history",
                rev,
                "NoGitHistory",
                "Repository has no commits yet (HEAD is unborn).",
            )

        iter_kwargs: dict[str, Any] = {"rev": rev}
        if self.max_commits is not None:
            iter_kwargs["max_count"] = self.max_commits

        try:
            raw_commits = list(repo.iter_commits(**iter_kwargs))
        except (ValueError, git.BadName, GitCommandError) as exc:
            return self._error_report(
                display_path,
                "no_history",
                rev,
                "NoGitHistory",
                f"No commit history available for revision '{rev}': {exc}",
            )

        if not raw_commits:
            return self._error_report(
                display_path,
                "no_history",
                rev,
                "NoGitHistory",
                f"No commits found for revision '{rev}'.",
            )

        # Sort chronologically (oldest first) for timeline and first/last tracking.
        raw_commits.sort(key=lambda commit: (commit.committed_date, commit.hexsha))

        commits: list[CommitInfo] = []
        file_acc: dict[str, _FileAccumulator] = defaultdict(_FileAccumulator)
        contributor_acc: dict[str, _ContributorAccumulator] = {}
        timeline_acc: dict[str, _TimelineAccumulator] = defaultdict(_TimelineAccumulator)

        total_additions = 0
        total_deletions = 0

        for commit in raw_commits:
            author_name = (commit.author.name or "Unknown").strip() or "Unknown"
            author_email = (commit.author.email or "").strip()
            author_id = _contributor_key(author_name, author_email)

            commit_dt = commit.committed_datetime.astimezone(timezone.utc)
            timestamp_iso = _format_utc_timestamp(commit_dt)
            date_key = commit_dt.strftime("%Y-%m-%d")

            stats_total = commit.stats.total
            stats_files = commit.stats.files

            commit_additions = int(stats_total.get("insertions", 0))
            commit_deletions = int(stats_total.get("deletions", 0))
            commit_total_changes = commit_additions + commit_deletions

            total_additions += commit_additions
            total_deletions += commit_deletions

            raw_message = commit.message
            if isinstance(raw_message, bytes):
                raw_message = raw_message.decode("utf-8", errors="replace")
            message = raw_message.strip()

            raw_summary = commit.summary
            if isinstance(raw_summary, bytes):
                raw_summary = raw_summary.decode("utf-8", errors="replace")
            summary = raw_summary.strip()

            commits.append(
                CommitInfo(
                    commit_hash=commit.hexsha,
                    short_hash=commit.hexsha[:7],
                    summary=summary,
                    message=message,
                    author_name=author_name,
                    author_email=author_email,
                    timestamp=timestamp_iso,
                    additions=commit_additions,
                    deletions=commit_deletions,
                    total_changes=commit_total_changes,
                    files_changed=len(stats_files),
                    is_merge=len(commit.parents) > 1,
                )
            )

            contributor = contributor_acc.get(author_id)
            if contributor is None:
                contributor = _ContributorAccumulator(
                    name=author_name,
                    email=author_email,
                    first_commit=timestamp_iso,
                    last_commit=timestamp_iso,
                )
                contributor_acc[author_id] = contributor
            contributor.commit_count += 1
            contributor.additions += commit_additions
            contributor.deletions += commit_deletions
            contributor.last_commit = timestamp_iso

            timeline_entry = timeline_acc[date_key]
            timeline_entry.commit_count += 1
            timeline_entry.additions += commit_additions
            timeline_entry.deletions += commit_deletions
            timeline_entry.contributors.add(author_id)

            for raw_path, file_stat in stats_files.items():
                normalized_path = _normalize_git_path(raw_path)
                file_additions = int(file_stat.get("insertions", 0))
                file_deletions = int(file_stat.get("deletions", 0))

                acc = file_acc[normalized_path]
                acc.commit_count += 1
                acc.additions += file_additions
                acc.deletions += file_deletions
                acc.authors.add(author_id)
                if not acc.first_modified:
                    acc.first_modified = timestamp_iso
                acc.last_modified = timestamp_iso

                contributor.files.add(normalized_path)
                timeline_entry.files.add(normalized_path)

        total_commits = len(commits)
        commit_counts = [acc.commit_count for acc in file_acc.values()]
        statistical_threshold = _compute_statistical_hotspot_threshold(
            commit_counts, self.hotspot_std_multiplier
        )

        file_metrics: list[FileEvolutionMetrics] = []
        for file_path, acc in file_acc.items():
            frequency = round(acc.commit_count / total_commits, 4)
            total_churn = acc.additions + acc.deletions
            meets_min_commits = acc.commit_count >= self.hotspot_min_commits
            meets_frequency = frequency >= self.hotspot_frequency_threshold
            meets_outlier = (
                statistical_threshold is not None
                and acc.commit_count > statistical_threshold
            )
            is_hotspot = meets_min_commits and (meets_frequency or meets_outlier)

            file_metrics.append(
                FileEvolutionMetrics(
                    file_path=file_path,
                    commit_count=acc.commit_count,
                    change_frequency=frequency,
                    additions=acc.additions,
                    deletions=acc.deletions,
                    total_churn=total_churn,
                    net_lines=acc.additions - acc.deletions,
                    author_count=len(acc.authors),
                    first_modified=acc.first_modified,
                    last_modified=acc.last_modified,
                    is_hotspot=is_hotspot,
                )
            )

        file_metrics.sort(
            key=lambda item: (-item.commit_count, -item.total_churn, item.file_path)
        )
        most_modified_files = file_metrics[: self.top_n_files]
        hotspots = [item for item in file_metrics if item.is_hotspot]

        contributors = [
            ContributorMetrics(
                name=acc.name,
                email=acc.email,
                commit_count=acc.commit_count,
                commit_share=round(acc.commit_count / total_commits, 4),
                additions=acc.additions,
                deletions=acc.deletions,
                total_churn=acc.additions + acc.deletions,
                files_touched=len(acc.files),
                first_commit=acc.first_commit,
                last_commit=acc.last_commit,
            )
            for acc in contributor_acc.values()
        ]
        contributors.sort(
            key=lambda item: (
                -item.commit_count,
                -item.total_churn,
                item.name.lower(),
                item.email.lower(),
            )
        )

        timeline = [
            TimelineEntry(
                date=date_key,
                commit_count=acc.commit_count,
                additions=acc.additions,
                deletions=acc.deletions,
                total_churn=acc.additions + acc.deletions,
                active_contributors=len(acc.contributors),
                files_changed=len(acc.files),
            )
            for date_key, acc in sorted(timeline_acc.items(), key=lambda pair: pair[0])
        ]

        return GitEvolutionReport(
            repository_path=display_path,
            status="ok",
            rev=rev,
            total_commits=total_commits,
            total_files_seen=len(file_metrics),
            total_additions=total_additions,
            total_deletions=total_deletions,
            total_churn=total_additions + total_deletions,
            hotspot_min_commits=self.hotspot_min_commits,
            hotspot_frequency_threshold=self.hotspot_frequency_threshold,
            hotspot_std_multiplier=self.hotspot_std_multiplier,
            hotspot_statistical_threshold=statistical_threshold,
            commits=commits,
            most_modified_files=most_modified_files,
            file_metrics=file_metrics,
            contributors=contributors,
            timeline=timeline,
            hotspots=hotspots,
        )


def analyze_git_evolution(
    repository_path: str | Path,
    rev: str = "HEAD",
    top_n_files: int = DEFAULT_TOP_N_FILES,
    hotspot_min_commits: int = DEFAULT_HOTSPOT_MIN_COMMITS,
    hotspot_frequency_threshold: float = DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
    hotspot_std_multiplier: float = DEFAULT_HOTSPOT_STD_MULTIPLIER,
    max_commits: int | None = None,
) -> GitEvolutionReport:
    """Convenience function to analyze Git evolution for a local repository."""
    analyzer = GitEvolutionAnalyzer(
        top_n_files=top_n_files,
        hotspot_min_commits=hotspot_min_commits,
        hotspot_frequency_threshold=hotspot_frequency_threshold,
        hotspot_std_multiplier=hotspot_std_multiplier,
        max_commits=max_commits,
    )
    return analyzer.analyze(repository_path, rev=rev)
