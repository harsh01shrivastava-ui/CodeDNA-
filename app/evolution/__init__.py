"""Git evolution analysis package for CodeDNA."""

from .git_analyzer import (
    CommitInfo,
    ContributorMetrics,
    DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD,
    DEFAULT_HOTSPOT_MIN_COMMITS,
    DEFAULT_HOTSPOT_STD_MULTIPLIER,
    DEFAULT_TOP_N_FILES,
    FileEvolutionMetrics,
    GitAnalysisError,
    GitEvolutionAnalyzer,
    GitEvolutionReport,
    KNOWN_LIMITATIONS,
    TimelineEntry,
    analyze_git_evolution,
)

__all__ = [
    "CommitInfo",
    "ContributorMetrics",
    "DEFAULT_HOTSPOT_FREQUENCY_THRESHOLD",
    "DEFAULT_HOTSPOT_MIN_COMMITS",
    "DEFAULT_HOTSPOT_STD_MULTIPLIER",
    "DEFAULT_TOP_N_FILES",
    "FileEvolutionMetrics",
    "GitAnalysisError",
    "GitEvolutionAnalyzer",
    "GitEvolutionReport",
    "KNOWN_LIMITATIONS",
    "TimelineEntry",
    "analyze_git_evolution",
]
