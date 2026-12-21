"""Unit tests for the CodeDNA repository scanner module."""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.scanner import (
    DEFAULT_IGNORED_DIRS,
    InvalidRepositoryPathError,
    RepositoryPermissionError,
    RepositoryScanner,
    UNKNOWN_LANGUAGE,
    detect_language,
    get_file_extension,
    scan_repository,
)


def _create_file(path: Path, content: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestLanguageMap(unittest.TestCase):
    """Tests for file extension and language detection helpers."""

    def test_get_file_extension_normalizes_case(self) -> None:
        self.assertEqual(get_file_extension("main.py"), ".py")
        self.assertEqual(get_file_extension("SCRIPT.PY"), ".py")
        self.assertEqual(get_file_extension("archive.tar.gz"), ".gz")
        self.assertEqual(get_file_extension("Dockerfile"), "")
        self.assertEqual(get_file_extension(".env"), "")

    def test_detect_language_extensions_and_filenames(self) -> None:
        self.assertEqual(detect_language("app/main.py"), "Python")
        self.assertEqual(detect_language("APP/MAIN.PY"), "Python")
        self.assertEqual(detect_language("web/index.ts"), "TypeScript")
        self.assertEqual(detect_language("web/App.tsx"), "TypeScript")
        self.assertEqual(detect_language("web/index.js"), "JavaScript")
        self.assertEqual(detect_language("cmd/server.go"), "Go")
        self.assertEqual(detect_language("Dockerfile"), "Dockerfile")
        self.assertEqual(detect_language("Makefile"), "Makefile")
        self.assertEqual(detect_language(".env"), UNKNOWN_LANGUAGE)
        self.assertEqual(detect_language("notes.unknownext"), UNKNOWN_LANGUAGE)


class TestRepositoryScanner(unittest.TestCase):
    """Tests for recursive scanning, filtering, counting, and error handling."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_scan_empty_repository(self) -> None:
        result = scan_repository(self.root)

        self.assertEqual(result.repository_path, self.root.resolve())
        self.assertEqual(result.total_files, 0)
        self.assertEqual(result.total_folders, 0)
        self.assertEqual(result.language_counts, {})
        self.assertEqual(result.extension_counts, {})
        self.assertEqual(result.files, [])
        self.assertEqual(result.folders, [])
        self.assertEqual(result.errors, [])

    def test_recursive_scan_counts_and_languages(self) -> None:
        _create_file(self.root / "main.py", "print('hello')\n")
        _create_file(self.root / "src" / "utils.PY", "def helper(): pass\n")
        _create_file(self.root / "src" / "nested" / "app.ts", "export const x = 1;\n")
        _create_file(self.root / "src" / "nested" / "index.js", "console.log(1);\n")
        _create_file(self.root / "Dockerfile", "FROM python:3.12\n")
        _create_file(self.root / "README.md", "# Demo\n")
        _create_file(self.root / "data.custom", "raw")
        (self.root / "empty_dir").mkdir()

        result = RepositoryScanner().scan(self.root)

        self.assertEqual(result.total_files, 7)
        self.assertEqual(result.total_folders, 3)  # empty_dir, src, src/nested
        self.assertEqual(result.folders, ["empty_dir", "src", "src/nested"])
        self.assertEqual(
            result.language_counts,
            {
                "Python": 2,
                "Dockerfile": 1,
                "JavaScript": 1,
                "Markdown": 1,
                "TypeScript": 1,
                "Unknown": 1,
            },
        )
        self.assertEqual(
            result.extension_counts,
            {
                ".py": 2,
                "": 1,
                ".custom": 1,
                ".js": 1,
                ".md": 1,
                ".ts": 1,
            },
        )
        self.assertEqual(result.errors, [])

    def test_ignores_default_directories(self) -> None:
        self.assertEqual(
            DEFAULT_IGNORED_DIRS,
            frozenset({".git", ".venv", "node_modules", "__pycache__"}),
        )

        _create_file(self.root / "app.py")
        _create_file(self.root / "pkg" / "mod.py")
        for ignored in (".git", ".venv", "node_modules", "__pycache__"):
            _create_file(self.root / ignored / "ignored.py")
            _create_file(self.root / "pkg" / ignored / "nested_ignored.js")

        result = scan_repository(self.root)

        self.assertEqual(result.total_files, 2)
        self.assertEqual(result.total_folders, 1)
        self.assertEqual(result.folders, ["pkg"])
        self.assertEqual([f.relative_path for f in result.files], ["app.py", "pkg/mod.py"])
        self.assertEqual(result.language_counts, {"Python": 2})

    def test_custom_ignored_dirs(self) -> None:
        _create_file(self.root / "main.py")
        _create_file(self.root / "build" / "out.js")
        _create_file(self.root / "__pycache__" / "main.cpython-315.pyc")

        result = scan_repository(self.root, ignored_dirs={"build"})

        self.assertEqual(result.total_files, 2)
        self.assertEqual(result.folders, ["__pycache__"])

    def test_skips_symlinks_to_files_and_dirs(self) -> None:
        target_file = _create_file(self.root / "real.py")
        outside_dir = self.root / "sub_target"
        _create_file(outside_dir / "nested.py")
        broken_link = self.root / "broken.py"
        file_link = self.root / "link.py"
        dir_link = self.root / "dir_link"
        try:
            broken_link.symlink_to(self.root / "does_not_exist.py")
            file_link.symlink_to(target_file)
            dir_link.symlink_to(outside_dir, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks are not supported in this environment.")

        result = scan_repository(self.root)

        self.assertEqual(result.total_files, 2)
        self.assertEqual(
            [f.relative_path for f in result.files],
            ["real.py", "sub_target/nested.py"],
        )

    def test_python_312_compatible_regular_file_check(self) -> None:
        _create_file(self.root / "app.py", "x = 1\n")
        (self.root / "nested_dir").mkdir()
        link_path = self.root / "sym.py"
        try:
            link_path.symlink_to(self.root / "app.py")
        except OSError:
            self.skipTest("Symlinks are not supported in this environment.")

        original_is_file = Path.is_file

        def py312_is_file(self_path: Path) -> bool:
            # Mimic Python 3.12 signature: no follow_symlinks keyword argument.
            return original_is_file(self_path)

        with patch.object(Path, "is_file", py312_is_file):
            result = scan_repository(self.root)

        self.assertEqual(result.total_files, 1)
        self.assertEqual(result.total_folders, 1)
        self.assertEqual([f.relative_path for f in result.files], ["app.py"])
        self.assertEqual(result.folders, ["nested_dir"])
        self.assertEqual(result.errors, [])

    def test_invalid_paths_raise_error(self) -> None:
        missing = self.root / "does_not_exist"
        regular_file = _create_file(self.root / "not_a_dir.py")

        for bad_path in (None, "", "   ", missing, regular_file):
            with self.subTest(bad_path=bad_path):
                with self.assertRaises(InvalidRepositoryPathError):
                    scan_repository(bad_path)  # type: ignore[arg-type]

    def test_root_permission_error_raises(self) -> None:
        with patch(
            "app.scanner.repository_scanner.os.scandir",
            side_effect=PermissionError(errno.EACCES, "Permission denied", str(self.root)),
        ):
            with self.assertRaises(RepositoryPermissionError):
                scan_repository(self.root)

    def test_nested_walk_permission_error_is_recorded(self) -> None:
        _create_file(self.root / "ok.py")
        blocked_dir = self.root / "restricted"
        blocked_dir.mkdir()

        def fake_walk(top, topdown=True, onerror=None, followlinks=False):
            if onerror is not None:
                onerror(PermissionError(errno.EACCES, "Permission denied", str(blocked_dir)))
            yield (str(top), ["restricted"], ["ok.py"])

        with patch("app.scanner.repository_scanner.os.walk", side_effect=fake_walk):
            result = scan_repository(self.root)

        self.assertEqual(result.total_files, 1)
        self.assertEqual(result.total_folders, 1)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0].path, "restricted")
        self.assertIn("Permission denied", result.errors[0].error)

    @unittest.skipIf(os.geteuid() == 0, "Root user bypasses POSIX directory permissions.")
    def test_real_nested_permission_error_continues_scan(self) -> None:
        _create_file(self.root / "readable.py")
        restricted = self.root / "restricted"
        _create_file(restricted / "secret.py")
        restricted.chmod(0o000)
        self.addCleanup(restricted.chmod, 0o755)

        result = scan_repository(self.root)

        self.assertEqual(result.total_files, 1)
        self.assertEqual([f.relative_path for f in result.files], ["readable.py"])
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0].path, "restricted")

    def test_file_permission_error_is_recorded(self) -> None:
        _create_file(self.root / "ok.py")
        bad_file = _create_file(self.root / "bad.py")
        original_lstat = Path.lstat

        def fake_lstat(self_path: Path, *args, **kwargs):
            if self_path == bad_file:
                raise PermissionError(errno.EACCES, "Permission denied", str(self_path))
            return original_lstat(self_path, *args, **kwargs)

        with patch.object(Path, "lstat", fake_lstat):
            result = scan_repository(self.root)

        self.assertEqual(result.total_files, 1)
        self.assertEqual([f.relative_path for f in result.files], ["ok.py"])
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0].path, "bad.py")

    def test_to_dict_is_json_serializable(self) -> None:
        _create_file(self.root / "main.py")
        result = scan_repository(self.root)
        payload = result.to_dict()

        serialized = json.dumps(payload)
        parsed = json.loads(serialized)

        self.assertEqual(parsed["total_files"], 1)
        self.assertEqual(parsed["total_folders"], 0)
        self.assertEqual(parsed["language_counts"], {"Python": 1})
        self.assertEqual(parsed["extension_counts"], {".py": 1})
        self.assertEqual(parsed["files"][0]["relative_path"], "main.py")
        self.assertEqual(parsed["errors"], [])


if __name__ == "__main__":
    unittest.main()
