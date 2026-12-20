"""Unit tests for the CodeDNA AST-based Python complexity analyzer."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import textwrap
import unittest

from app.analyzer import (
    ComplexityAnalyzer,
    DEFAULT_COMPLEXITY_THRESHOLD,
    DEFAULT_LONG_FUNCTION_THRESHOLD,
    analyze_python_file,
    analyze_python_files,
    analyze_python_source,
    count_lines,
)


def _create_file(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestLineMetrics(unittest.TestCase):
    """Tests for line-level counting."""

    def test_empty_source(self) -> None:
        metrics = count_lines("")
        self.assertEqual(metrics.total_lines, 0)
        self.assertEqual(metrics.blank_lines, 0)
        self.assertEqual(metrics.comment_lines, 0)
        self.assertEqual(metrics.code_lines, 0)

    def test_counts_blank_comment_and_code_lines(self) -> None:
        source = textwrap.dedent(
            """\
            # Module header comment

            x = 1  # inline comment counts as code
                # indented comment line
            y = x + 2

            print(y)
            """
        )
        metrics = count_lines(source)

        self.assertEqual(metrics.total_lines, 7)
        self.assertEqual(metrics.blank_lines, 2)
        self.assertEqual(metrics.comment_lines, 2)
        self.assertEqual(metrics.code_lines, 3)
        self.assertEqual(
            metrics.total_lines,
            metrics.blank_lines + metrics.comment_lines + metrics.code_lines,
        )


class TestComplexityAnalyzer(unittest.TestCase):
    """Tests for AST extraction, cyclomatic complexity, thresholds, and errors."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_invalid_thresholds_raise_value_error(self) -> None:
        for bad_value in (0, -3, True, "10", 2.5):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValueError):
                    ComplexityAnalyzer(complexity_threshold=bad_value)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    ComplexityAnalyzer(long_function_threshold=bad_value)  # type: ignore[arg-type]

    def test_empty_file_analysis(self) -> None:
        result = analyze_python_source("", file_path="empty.py")

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.file_path, "empty.py")
        self.assertEqual(result.line_metrics.total_lines, 0)
        self.assertEqual(result.function_count, 0)
        self.assertEqual(result.method_count, 0)
        self.assertEqual(result.class_count, 0)
        self.assertEqual(result.complex_functions, [])
        self.assertEqual(result.long_functions, [])
        self.assertIsNone(result.error)

    def test_identifies_functions_classes_methods_and_nested_scopes(self) -> None:
        source = textwrap.dedent(
            """\
            def top_level(a):
                def inner():
                    return a + 1
                return inner()

            async def fetch():
                return True

            class Service:
                def run(self):
                    def helper():
                        return 1
                    return helper()

                async def close(self):
                    return None

                class InnerConfig:
                    def validate(self):
                        return True
            """
        )
        result = analyze_python_source(source, file_path="service.py")

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.class_count, 2)
        self.assertEqual(result.function_count, 4)  # top_level, inner, fetch, helper
        self.assertEqual(result.method_count, 3)  # run, close, validate

        by_name = {item.qualified_name: item for item in result.functions}
        self.assertEqual(by_name["top_level"].kind, "function")
        self.assertIsNone(by_name["top_level"].class_name)
        self.assertEqual(by_name["top_level.inner"].kind, "function")
        self.assertIsNone(by_name["top_level.inner"].class_name)
        self.assertTrue(by_name["fetch"].is_async)

        self.assertEqual(by_name["Service.run"].kind, "method")
        self.assertEqual(by_name["Service.run"].class_name, "Service")
        self.assertEqual(by_name["Service.run.helper"].kind, "function")
        self.assertIsNone(by_name["Service.run.helper"].class_name)
        self.assertTrue(by_name["Service.close"].is_async)

        self.assertEqual(by_name["Service.InnerConfig.validate"].kind, "method")
        self.assertEqual(
            by_name["Service.InnerConfig.validate"].class_name,
            "Service.InnerConfig",
        )

        classes_by_name = {cls.qualified_name: cls for cls in result.classes}
        self.assertEqual(classes_by_name["Service"].methods, ["run", "close"])
        self.assertEqual(classes_by_name["Service.InnerConfig"].methods, ["validate"])

    def test_cyclomatic_complexity_for_branching_constructs(self) -> None:
        source = textwrap.dedent(
            """\
            def straight_line(x):
                return x * 2

            def if_elif_else(x):
                if x > 0:
                    return 1
                elif x < 0:
                    return -1
                else:
                    return 0

            async def loops_and_errors(items):
                total = 0
                for item in items:
                    total += item
                async for value in items:
                    total += value
                while total < 10:
                    total += 1
                try:
                    return 10 / total
                except ZeroDivisionError:
                    return 0
                except ValueError:
                    return -1

            def expressions_and_booleans(a, b, c, items):
                flag = a if b else c
                if a and b or c:
                    return [x for x in items if x > 0 and x < 10]
                return flag

            def match_example(value):
                match value:
                    case 1:
                        return "one"
                    case 2 | 3:
                        return "few"
                    case _ if isinstance(value, str):
                        return "str"
                    case _:
                        return "other"
            """
        )
        result = analyze_python_source(source)
        by_name = {item.qualified_name: item.cyclomatic_complexity for item in result.functions}

        self.assertEqual(by_name["straight_line"], 1)
        self.assertEqual(by_name["if_elif_else"], 3)  # base 1 + if + elif
        self.assertEqual(by_name["loops_and_errors"], 6)  # base 1 + for + async for + while + 2 except
        # base 1 + IfExp + If + BoolOp(or: +1) + BoolOp(and: +1)
        # + comprehension(+1) + comp if(+1) + comp BoolOp(and: +1) = 8
        self.assertEqual(by_name["expressions_and_booleans"], 8)
        # base 1 + case 1 + case 2|3 + guarded wildcard = 4 (bare case _ adds 0)
        self.assertEqual(by_name["match_example"], 4)

    def test_nested_definitions_do_not_inflate_outer_complexity(self) -> None:
        source = textwrap.dedent(
            """\
            def outer(x):
                def inner(y):
                    if y > 0:
                        return 1
                    elif y < 0:
                        return -1
                    return 0

                class Helper:
                    def check(self, z):
                        return 1 if z else 0

                return inner(x) + Helper().check(x)
            """
        )
        result = analyze_python_source(source)
        by_name = {item.qualified_name: item.cyclomatic_complexity for item in result.functions}

        self.assertEqual(by_name["outer"], 1)
        self.assertEqual(by_name["outer.inner"], 3)
        self.assertEqual(by_name["outer.Helper.check"], 2)

    def test_configurable_complexity_threshold_boundary(self) -> None:
        source = textwrap.dedent(
            """\
            def exact_three(x):
                if x == 1:
                    return 1
                elif x == 2:
                    return 2
                return 3

            def four_branches(x):
                if x == 1:
                    return 1
                elif x == 2:
                    return 2
                elif x == 3:
                    return 3
                return 4
            """
        )
        result = analyze_python_source(source, complexity_threshold=3)

        self.assertEqual(result.complex_functions, ["four_branches"])
        by_name = {item.qualified_name: item for item in result.functions}
        self.assertEqual(by_name["exact_three"].cyclomatic_complexity, 3)
        self.assertFalse(by_name["exact_three"].is_complex)
        self.assertEqual(by_name["four_branches"].cyclomatic_complexity, 4)
        self.assertTrue(by_name["four_branches"].is_complex)

    def test_configurable_long_function_threshold_boundary(self) -> None:
        source = textwrap.dedent(
            """\
            def exactly_four_lines():
                a = 1
                b = 2
                return a + b

            def five_lines():
                a = 1
                b = 2
                c = 3
                return a + b + c
            """
        )
        result = analyze_python_source(source, long_function_threshold=4)

        self.assertEqual(result.long_functions, ["five_lines"])
        by_name = {item.qualified_name: item for item in result.functions}
        self.assertEqual(by_name["exactly_four_lines"].line_count, 4)
        self.assertFalse(by_name["exactly_four_lines"].is_long)
        self.assertEqual(by_name["five_lines"].line_count, 5)
        self.assertTrue(by_name["five_lines"].is_long)

    def test_syntax_error_is_handled_gracefully(self) -> None:
        bad_source = textwrap.dedent(
            """\
            # Broken file
            def broken(:
                return 1
            """
        )
        result = analyze_python_source(bad_source, file_path="broken.py")

        self.assertEqual(result.status, "syntax_error")
        self.assertEqual(result.line_metrics.total_lines, 3)
        self.assertEqual(result.line_metrics.comment_lines, 1)
        self.assertEqual(result.line_metrics.code_lines, 2)
        self.assertEqual(result.functions, [])
        self.assertEqual(result.classes, [])
        self.assertIsNotNone(result.error)
        assert result.error is not None
        self.assertEqual(result.error.type, "SyntaxError")
        self.assertEqual(result.error.line, 2)

    def test_missing_and_non_utf8_files_return_error_result(self) -> None:
        missing_result = analyze_python_file(self.root / "missing.py")
        self.assertEqual(missing_result.status, "error")
        self.assertIsNotNone(missing_result.error)
        assert missing_result.error is not None
        self.assertEqual(missing_result.error.type, "FileNotFoundError")

        binary_file = self.root / "invalid_utf8.py"
        binary_file.write_bytes(b"\xff\xfe\x00\x01")
        encoding_result = analyze_python_file(binary_file)
        self.assertEqual(encoding_result.status, "error")
        self.assertIsNotNone(encoding_result.error)
        assert encoding_result.error is not None
        self.assertEqual(encoding_result.error.type, "UnicodeDecodeError")

    def test_batch_analysis_aggregates_and_survives_errors(self) -> None:
        valid_file = _create_file(
            self.root / "good.py",
            textwrap.dedent(
                """\
                # Valid module
                class Worker:
                    def execute(self, x):
                        if x > 0:
                            if x > 10:
                                return "big"
                            return "small"
                        return "none"

                def helper():
                    return 42
                """
            ),
        )
        broken_file = _create_file(self.root / "broken.py", "def bad(:\n    pass\n")
        missing_file = self.root / "missing.py"

        report = analyze_python_files(
            [valid_file, broken_file, missing_file],
            complexity_threshold=2,
            long_function_threshold=4,
        )

        self.assertEqual(report.complexity_threshold, 2)
        self.assertEqual(report.long_function_threshold, 4)
        self.assertEqual(report.total_files, 3)
        self.assertEqual(report.analyzed_files, 1)
        self.assertEqual(report.error_files, 2)
        self.assertEqual(report.total_functions, 1)
        self.assertEqual(report.total_methods, 1)
        self.assertEqual(report.total_classes, 1)
        self.assertEqual(report.line_metrics.total_lines, 13)  # 11 in good.py + 2 in broken.py
        self.assertEqual(len(report.complex_functions), 1)
        self.assertEqual(report.complex_functions[0]["qualified_name"], "Worker.execute")
        self.assertEqual(report.complex_functions[0]["cyclomatic_complexity"], 3)
        self.assertEqual(len(report.long_functions), 1)
        self.assertEqual(report.long_functions[0]["qualified_name"], "Worker.execute")
        self.assertEqual(report.long_functions[0]["line_count"], 6)

    def test_default_thresholds_and_json_serialization(self) -> None:
        self.assertEqual(DEFAULT_COMPLEXITY_THRESHOLD, 10)
        self.assertEqual(DEFAULT_LONG_FUNCTION_THRESHOLD, 50)

        py_file = _create_file(self.root / "sample.py", "def greet():\n    return 'hi'\n")
        report = analyze_python_files([py_file])
        payload = report.to_dict()

        parsed = json.loads(json.dumps(payload))
        self.assertEqual(parsed["total_files"], 1)
        self.assertEqual(parsed["analyzed_files"], 1)
        self.assertEqual(parsed["error_files"], 0)
        self.assertEqual(parsed["files"][0]["summary"]["function_count"], 1)
        self.assertEqual(parsed["files"][0]["functions"][0]["name"], "greet")
        self.assertIsNone(parsed["files"][0]["error"])


if __name__ == "__main__":
    unittest.main()
