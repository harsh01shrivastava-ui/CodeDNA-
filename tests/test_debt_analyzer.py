"""Unit tests for the CodeDNA technical debt analyzer."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import textwrap
import unittest

from app.debt import (
    DebtFinding,
    DebtThresholds,
    KNOWN_LIMITATIONS,
    SEVERITY_POINTS,
    TechnicalDebtAnalyzer,
    analyze_technical_debt_files,
    analyze_technical_debt_source,
    calculate_debt_score,
)


def _create_file(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestDebtThresholdsAndScore(unittest.TestCase):
    """Tests for threshold validation and explainable debt score calculation."""

    def test_invalid_thresholds_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            DebtThresholds(complexity_threshold=0)
        with self.assertRaises(ValueError):
            DebtThresholds(complexity_threshold=15, high_complexity_threshold=10)
        with self.assertRaises(ValueError):
            DebtThresholds(long_function_threshold=80, very_long_function_threshold=40)
        with self.assertRaises(ValueError):
            DebtThresholds(near_duplicate_similarity_threshold=1.5)
        with self.assertRaises(ValueError):
            DebtThresholds(near_duplicate_similarity_threshold=0.0)

    def test_calculate_debt_score_is_explainable_and_bounded(self) -> None:
        findings = [
            DebtFinding(
                finding_id="TD-001",
                category="high_complexity",
                severity="high",
                confidence="high",
                file_path="a.py",
                symbol="f",
                start_line=1,
                end_line=20,
                metric_value=22,
                threshold=10,
                points=SEVERITY_POINTS["high"],
                message="Complex",
                recommendation="Refactor",
            ),
            DebtFinding(
                finding_id="TD-002",
                category="unused_import",
                severity="low",
                confidence="heuristic",
                file_path="a.py",
                symbol="os",
                start_line=1,
                end_line=1,
                metric_value=1,
                threshold=0,
                points=SEVERITY_POINTS["low"],
                message="Unused",
                recommendation="Remove",
            ),
        ]

        # 200 code lines -> effective_blocks = 2.0
        # raw_points = 12 + 2 = 14 -> density = 7.0 -> score = 14.0 -> Grade A
        score = calculate_debt_score(findings, code_lines=200)
        self.assertEqual(score.raw_debt_points, 14)
        self.assertEqual(score.debt_density, 7.0)
        self.assertEqual(score.score, 14.0)
        self.assertEqual(score.grade, "A")
        self.assertEqual(score.rating, "Low")
        self.assertEqual(score.points_by_severity["high"], 12)
        self.assertEqual(score.points_by_severity["low"], 2)
        self.assertEqual(
            score.points_by_category,
            {"high_complexity": 12, "unused_import": 2},
        )
        self.assertIn("debt_density", score.formula)

        # Ensure score caps at 100.0
        heavy_findings = [
            DebtFinding(
                finding_id=f"TD-{i:03d}",
                category="high_complexity",
                severity="critical",
                confidence="high",
                file_path="a.py",
                symbol=f"f{i}",
                start_line=1,
                end_line=10,
                metric_value=40,
                threshold=10,
                points=SEVERITY_POINTS["critical"],
                message="Critical",
                recommendation="Split",
            )
            for i in range(10)
        ]
        capped = calculate_debt_score(heavy_findings, code_lines=100)
        self.assertEqual(capped.score, 100.0)
        self.assertEqual(capped.grade, "F")


class TestTechnicalDebtAnalyzer(unittest.TestCase):
    """Tests for maintainability findings, clones, unused imports, and errors."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_clean_code_has_zero_debt(self) -> None:
        source = textwrap.dedent(
            """\
            def greet(name: str) -> str:
                return f"Hello, {name}!"
            """
        )
        report = analyze_technical_debt_source(source, file_path="clean.py")

        self.assertEqual(report.analyzed_files, 1)
        self.assertEqual(report.total_findings, 0)
        self.assertEqual(report.debt_score.score, 0.0)
        self.assertEqual(report.debt_score.grade, "A")

    def test_detects_complexity_and_long_function_with_severities(self) -> None:
        source = textwrap.dedent(
            """\
            def branchy(x):
                if x == 1:
                    return 1
                elif x == 2:
                    return 2
                elif x == 3:
                    return 3
                elif x == 4:
                    return 4
                elif x == 5:
                    return 5
                return 0
            """
        )
        thresholds = DebtThresholds(
            complexity_threshold=2,
            high_complexity_threshold=4,
            critical_complexity_threshold=5,
            long_function_threshold=5,
            very_long_function_threshold=10,
        )
        report = analyze_technical_debt_source(
            source, file_path="branchy.py", thresholds=thresholds
        )

        by_cat = {f.category: f for f in report.findings}
        self.assertIn("high_complexity", by_cat)
        self.assertIn("long_function", by_cat)
        # branchy has complexity 6 (> critical 5) and 12 lines (> very long 10)
        self.assertEqual(by_cat["high_complexity"].severity, "critical")
        self.assertEqual(by_cat["long_function"].severity, "high")
        self.assertTrue(bool(by_cat["high_complexity"].recommendation))
        self.assertTrue(bool(by_cat["long_function"].recommendation))

    def test_detects_large_class_and_large_file(self) -> None:
        methods = "\n".join(
            f"    def m{i}(self):\n        return {i}\n" for i in range(4)
        )
        source = f"class Big:\n{methods}"
        thresholds = DebtThresholds(
            large_class_line_threshold=5,
            very_large_class_line_threshold=20,
            large_class_method_threshold=3,
            very_large_class_method_threshold=10,
            large_file_line_threshold=8,
            very_large_file_line_threshold=30,
        )
        report = analyze_technical_debt_source(
            source, file_path="big.py", thresholds=thresholds
        )

        categories = [f.category for f in report.findings]
        self.assertIn("large_file", categories)
        self.assertEqual(categories.count("large_class"), 2)  # lines + method count

    def test_detects_exact_duplicate_blocks_across_and_within_files(self) -> None:
        shared_block = textwrap.dedent(
            """\
            a = 1
            b = 2
            c = a + b
            d = c * 3
            e = d - 4
            f = e / 5
            result = f + 6
            """
        )
        file_a = _create_file(
            self.root / "mod_a.py",
            f"def first():\n{textwrap.indent(shared_block, '    ')}\n    return result\n",
        )
        file_b = _create_file(
            self.root / "mod_b.py",
            f"def second():\n{textwrap.indent(shared_block, '    ')}\n    return result\n",
        )
        thresholds = DebtThresholds(duplicate_block_min_lines=5)
        report = analyze_technical_debt_files([file_a, file_b], thresholds=thresholds)

        exact_findings = [f for f in report.findings if f.category == "duplicate_code"]
        self.assertGreaterEqual(len(exact_findings), 1)
        dup = exact_findings[0]
        self.assertEqual(dup.confidence, "high")
        self.assertGreaterEqual(dup.metric_value, 7)
        self.assertEqual(len(dup.related_locations), 1)
        self.assertTrue(dup.related_locations[0]["file_path"].endswith("mod_b.py"))

    def test_detects_near_duplicate_ast_clones(self) -> None:
        source = textwrap.dedent(
            """\
            def compute_alpha(values):
                total = 0
                for item in values:
                    if item > 0:
                        total += item * 2
                    else:
                        total -= 1
                return total

            def compute_beta(numbers):
                acc = 0
                for entry in numbers:
                    if entry > 10:
                        acc += entry * 3
                    else:
                        acc -= 5
                return acc
            """
        )
        thresholds = DebtThresholds(
            duplicate_block_min_lines=5,
            near_duplicate_similarity_threshold=0.85,
        )
        report = analyze_technical_debt_source(
            source, file_path="clones.py", thresholds=thresholds
        )

        near_findings = [f for f in report.findings if f.category == "near_duplicate_code"]
        self.assertEqual(len(near_findings), 1)
        self.assertEqual(near_findings[0].confidence, "medium")
        self.assertEqual(near_findings[0].severity, "low")
        self.assertGreaterEqual(near_findings[0].metric_value, 0.85)
        self.assertEqual(near_findings[0].symbol, "compute_alpha")
        self.assertEqual(near_findings[0].related_locations[0]["symbol"], "compute_beta")

    def test_unused_import_detection_and_false_positive_guards(self) -> None:
        source = textwrap.dedent(
            """\
            from __future__ import annotations
            import json
            import os.path
            import re
            from pathlib import Path
            from typing import Any
            from collections import *

            try:
                import optional_speedup
            except ImportError:
                optional_speedup = None

            __all__ = ["Path"]

            def process(data: "Any") -> str:
                return os.path.join("a", "b")
            """
        )
        report = analyze_technical_debt_source(source, file_path="module.py")
        unused = [f for f in report.findings if f.category == "unused_import"]
        unused_names = sorted(f.symbol for f in unused if f.symbol is not None)

        # json and re are unused; os, Path (__all__), Any (string annotation),
        # optional_speedup (ImportError guard), annotations (__future__), * are NOT flagged.
        self.assertEqual(unused_names, ["json", "re"])
        self.assertTrue(all(f.confidence == "heuristic" for f in unused))
        self.assertTrue(all(f.severity == "low" for f in unused))

        # __init__.py re-exports are skipped
        init_report = analyze_technical_debt_source(
            "import json\nimport os\n", file_path="pkg/__init__.py"
        )
        self.assertEqual(
            [f for f in init_report.findings if f.category == "unused_import"], []
        )

    def test_handles_syntax_unsupported_missing_and_binary_files(self) -> None:
        good = _create_file(self.root / "good.py", "def ok():\n    return 1\n")
        broken = _create_file(self.root / "broken.py", "def bad(:\n    pass\n")
        js_file = _create_file(self.root / "app.js", "console.log('hi');\n")
        binary = self.root / "binary.py"
        binary.write_bytes(b"\xff\xfe\x00\x01")
        missing = self.root / "missing.py"

        report = analyze_technical_debt_files([good, broken, js_file, binary, missing])

        self.assertEqual(report.total_files, 5)
        self.assertEqual(report.analyzed_files, 1)
        self.assertEqual(report.unsupported_files, 1)
        self.assertEqual(report.error_files, 3)

        by_name = {Path(f.file_path).name: f for f in report.files}
        self.assertEqual(by_name["good.py"].status, "ok")
        self.assertEqual(by_name["broken.py"].status, "syntax_error")
        self.assertEqual(by_name["app.js"].status, "unsupported")
        self.assertEqual(by_name["binary.py"].status, "error")
        self.assertEqual(by_name["missing.py"].status, "error")

    def test_to_dict_is_json_serializable(self) -> None:
        py_file = _create_file(self.root / "sample.py", "import os\n\nx = 1\n")
        report = TechnicalDebtAnalyzer().analyze_files([py_file])
        payload = report.to_dict()
        parsed = json.loads(json.dumps(payload))

        self.assertEqual(parsed["total_files"], 1)
        self.assertEqual(parsed["analyzed_files"], 1)
        self.assertEqual(parsed["total_findings"], 1)
        self.assertEqual(parsed["limitations"], list(KNOWN_LIMITATIONS))
        self.assertIn("formula", parsed["debt_score"])
        self.assertEqual(parsed["findings"][0]["category"], "unused_import")


if __name__ == "__main__":
    unittest.main()
