"""Technical debt analysis package for CodeDNA."""

from .debt_analyzer import (
    DebtError,
    DebtFinding,
    DebtReport,
    DebtScore,
    DebtThresholds,
    FileDebtResult,
    KNOWN_LIMITATIONS,
    SEVERITY_POINTS,
    SUPPORTED_PYTHON_EXTENSIONS,
    TechnicalDebtAnalyzer,
    analyze_technical_debt_files,
    analyze_technical_debt_source,
    calculate_debt_score,
)

__all__ = [
    "DebtError",
    "DebtFinding",
    "DebtReport",
    "DebtScore",
    "DebtThresholds",
    "FileDebtResult",
    "KNOWN_LIMITATIONS",
    "SEVERITY_POINTS",
    "SUPPORTED_PYTHON_EXTENSIONS",
    "TechnicalDebtAnalyzer",
    "analyze_technical_debt_files",
    "analyze_technical_debt_source",
    "calculate_debt_score",
]
