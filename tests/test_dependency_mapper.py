"""Unit tests for the CodeDNA AST-based dependency mapper."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import tempfile
import textwrap
import unittest

import networkx as nx

from app.graph import (
    DEFAULT_HIGH_CONNECTIVITY_THRESHOLD,
    DependencyMapper,
    extract_imports,
    map_repository_dependencies,
    path_to_module_name,
)


def _create_file(path: Path, content: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestDependencyHelpers(unittest.TestCase):
    """Tests for module naming and AST import extraction helpers."""

    def test_path_to_module_name(self) -> None:
        self.assertEqual(
            path_to_module_name("app/scanner/language_map.py"),
            "app.scanner.language_map",
        )
        self.assertEqual(path_to_module_name("app/scanner/__init__.py"), "app.scanner")
        self.assertEqual(path_to_module_name("main.py"), "main")
        self.assertEqual(path_to_module_name("__init__.py"), "")

    def test_extract_imports_covers_all_forms(self) -> None:
        source = textwrap.dedent(
            """\
            import os, json as js
            from pathlib import Path
            from . import helper
            from ..core.utils import clean as tidy

            def load():
                import networkx as nx
                return nx
            """
        )
        tree = ast.parse(source)
        imports = extract_imports(tree)

        self.assertEqual(len(imports), 6)
        self.assertEqual(
            [(item.statement_type, item.module, item.imported_name, item.alias, item.level) for item in imports],
            [
                ("import", "json", None, "js", 0),
                ("import", "os", None, None, 0),
                ("from_import", "pathlib", "Path", None, 0),
                ("from_import", "", "helper", None, 1),
                ("from_import", "core.utils", "clean", "tidy", 2),
                ("import", "networkx", None, "nx", 0),
            ],
        )


class TestDependencyMapper(unittest.TestCase):
    """Tests for import resolution, NetworkX graph building, cycles, and errors."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_invalid_threshold_raises_value_error(self) -> None:
        for bad_value in (0, -2, True, "3", 1.5):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValueError):
                    DependencyMapper(high_connectivity_threshold=bad_value)  # type: ignore[arg-type]

    def test_empty_file_list(self) -> None:
        report = map_repository_dependencies(self.root, [])

        self.assertEqual(report.total_files, 0)
        self.assertEqual(report.analyzed_files, 0)
        self.assertEqual(report.error_files, 0)
        self.assertEqual(report.node_count, 0)
        self.assertEqual(report.edge_count, 0)
        self.assertEqual(report.circular_dependencies, [])
        self.assertEqual(report.highly_connected_modules, [])
        self.assertIsInstance(report.graph, nx.DiGraph)

    def test_internal_external_and_relative_imports(self) -> None:
        init_file = _create_file(
            self.root / "pkg" / "__init__.py",
            "from .sub.helper import compute\n",
        )
        core_file = _create_file(
            self.root / "pkg" / "core.py",
            textwrap.dedent(
                """\
                import os
                import fastapi
                from . import utils
                from .sub.helper import compute
                """
            ),
        )
        utils_file = _create_file(
            self.root / "pkg" / "utils.py",
            "from pathlib import Path\n",
        )
        sub_init = _create_file(self.root / "pkg" / "sub" / "__init__.py", "")
        helper_file = _create_file(
            self.root / "pkg" / "sub" / "helper.py",
            "from ..utils import Path\nimport networkx as nx\n",
        )

        # Include a duplicate path to ensure deduplication works.
        report = map_repository_dependencies(
            self.root,
            [init_file, core_file, utils_file, sub_init, helper_file, core_file],
        )

        self.assertEqual(report.total_files, 5)
        self.assertEqual(report.analyzed_files, 5)
        self.assertEqual(report.error_files, 0)
        self.assertEqual(report.unresolved_imports, [])

        self.assertEqual(
            report.file_dependencies["pkg/__init__.py"],
            ["pkg/sub/helper.py"],
        )
        self.assertEqual(
            report.file_dependencies["pkg/core.py"],
            ["pkg/sub/helper.py", "pkg/utils.py"],
        )
        self.assertEqual(
            report.file_dependencies["pkg/sub/helper.py"],
            ["pkg/utils.py"],
        )
        self.assertEqual(report.file_dependencies["pkg/utils.py"], [])

        self.assertEqual(report.external_libraries, ["fastapi", "networkx", "os", "pathlib"])
        self.assertEqual(report.standard_libraries, ["os", "pathlib"])
        self.assertEqual(report.third_party_libraries, ["fastapi", "networkx"])

        self.assertIsInstance(report.graph, nx.DiGraph)
        self.assertTrue(report.graph.has_edge("pkg/core.py", "pkg/utils.py"))
        self.assertTrue(report.graph.has_edge("pkg/core.py", "pkg/sub/helper.py"))
        self.assertEqual(
            report.graph.edges["pkg/core.py", "pkg/utils.py"]["imported_names"],
            [".utils"],
        )
        self.assertEqual(report.circular_dependencies, [])

    def test_self_import_is_not_added_as_self_loop(self) -> None:
        self_file = _create_file(
            self.root / "self_mod.py",
            "import self_mod\n",
        )
        report = map_repository_dependencies(self.root, [self_file])

        self.assertEqual(report.edge_count, 0)
        self.assertEqual(report.file_dependencies["self_mod.py"], [])
        self.assertEqual(report.circular_dependencies, [])

    def test_detects_two_node_and_three_node_circular_dependencies(self) -> None:
        a = _create_file(self.root / "a.py", "import b\n")
        b = _create_file(self.root / "b.py", "import a\n")
        x = _create_file(self.root / "x.py", "from y import val\n")
        y = _create_file(self.root / "y.py", "from z import val\n")
        z = _create_file(self.root / "z.py", "from x import val\n")

        report = map_repository_dependencies(self.root, [a, b, x, y, z])

        self.assertEqual(
            report.circular_dependencies,
            [
                ["a.py", "b.py"],
                ["x.py", "y.py", "z.py"],
            ],
        )

    def test_identifies_highly_connected_modules_with_threshold(self) -> None:
        hub = _create_file(self.root / "hub.py", "import dep_d\n")
        dep_a = _create_file(self.root / "dep_a.py", "import hub\n")
        dep_b = _create_file(self.root / "dep_b.py", "import hub\n")
        dep_c = _create_file(self.root / "dep_c.py", "import hub\n")
        dep_d = _create_file(self.root / "dep_d.py", "")

        # hub: in=3, out=1, total=4. Everyone else: total=1.
        report = map_repository_dependencies(
            self.root,
            [hub, dep_a, dep_b, dep_c, dep_d],
            high_connectivity_threshold=4,
        )

        self.assertEqual(len(report.highly_connected_modules), 1)
        top = report.highly_connected_modules[0]
        self.assertEqual(top.file_path, "hub.py")
        self.assertEqual(top.in_degree, 3)
        self.assertEqual(top.out_degree, 1)
        self.assertEqual(top.total_degree, 4)
        self.assertTrue(top.is_highly_connected)

    def test_unresolved_imports_are_handled_gracefully(self) -> None:
        pkg_init = _create_file(self.root / "app" / "__init__.py", "")
        mod = _create_file(
            self.root / "app" / "service.py",
            textwrap.dedent(
                """\
                from ...outside import secret
                from .missing_sibling import helper
                from app.does_not_exist import thing
                """
            ),
        )

        report = map_repository_dependencies(self.root, [pkg_init, mod])

        self.assertEqual(report.analyzed_files, 2)
        self.assertEqual(report.error_files, 0)
        self.assertEqual(len(report.unresolved_imports), 3)
        self.assertEqual(
            [item["module"] for item in report.unresolved_imports],
            ["outside", "missing_sibling", "app.does_not_exist"],
        )
        self.assertTrue(
            all(item["category"] == "unresolved" for item in report.unresolved_imports)
        )

    def test_syntax_missing_and_non_utf8_files_do_not_crash(self) -> None:
        good_a = _create_file(self.root / "good_a.py", "import good_b\n")
        good_b = _create_file(self.root / "good_b.py", "VALUE = 1\n")
        broken = _create_file(self.root / "broken.py", "def bad(:\n    pass\n")
        binary = self.root / "binary.py"
        binary.write_bytes(b"\xff\xfe\x00\x01")
        missing = self.root / "missing.py"

        report = map_repository_dependencies(
            self.root,
            [good_a, good_b, broken, binary, missing],
        )

        self.assertEqual(report.total_files, 5)
        self.assertEqual(report.analyzed_files, 2)
        self.assertEqual(report.error_files, 3)
        self.assertEqual(report.file_dependencies["good_a.py"], ["good_b.py"])

        by_file = {item.file_path: item for item in report.files}
        self.assertEqual(by_file["broken.py"].status, "syntax_error")
        self.assertIsNotNone(by_file["broken.py"].error)
        self.assertEqual(by_file["binary.py"].status, "error")
        self.assertEqual(by_file["binary.py"].error.type, "UnicodeDecodeError")  # type: ignore[union-attr]
        self.assertEqual(by_file["missing.py"].status, "error")
        self.assertEqual(by_file["missing.py"].error.type, "FileNotFoundError")  # type: ignore[union-attr]

    def test_to_dict_is_json_serializable_and_excludes_live_graph(self) -> None:
        self.assertEqual(DEFAULT_HIGH_CONNECTIVITY_THRESHOLD, 3)

        a = _create_file(self.root / "a.py", "import b\nimport os\n")
        b = _create_file(self.root / "b.py", "x = 1\n")

        report = map_repository_dependencies(self.root, [a, b])
        payload = report.to_dict()

        serialized = json.dumps(payload)
        parsed = json.loads(serialized)

        self.assertEqual(parsed["graph"]["node_count"], 2)
        self.assertEqual(parsed["graph"]["edge_count"], 1)
        self.assertEqual(parsed["file_dependencies"], {"a.py": ["b.py"], "b.py": []})
        self.assertEqual(parsed["external_libraries"], ["os"])
        self.assertEqual(parsed["circular_dependencies"], [])


if __name__ == "__main__":
    unittest.main()
