"""Tests for Vercel serverless mode, safe archive extraction, and GitHub API fallback."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.index import app as vercel_app
from app.api import (
    ArchiveLimits,
    GitHubCloneError,
    GitHubRepoSpec,
    fetch_github_evolution,
    get_runtime_features,
    is_serverless_mode,
    safe_extract_tarball,
    should_use_github_archive,
)
from app.api.github_archive import _SafeGitHubRedirectHandler, _scrub_secrets
from app.main import create_app


def _write_tar_gz(
    path: Path,
    entries: list[tuple[str, bytes | str, str]],
) -> Path:
    """Create a .tar.gz archive from ``(name, payload, kind)`` tuples.

    ``kind`` is one of ``"file"``, ``"dir"``, ``"symlink"``, ``"hardlink"``.
    """
    with tarfile.open(path, mode="w:gz") as archive:
        for name, payload, kind in entries:
            info = tarfile.TarInfo(name=name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = str(payload)
                archive.addfile(info)
            elif kind == "hardlink":
                info.type = tarfile.LNKTYPE
                info.linkname = str(payload)
                archive.addfile(info)
            else:
                data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return path


class TestRuntimeDetection(unittest.TestCase):
    """Tests for local vs. serverless runtime capability flags."""

    def test_local_default_features(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with patch("app.api.runtime.shutil.which", return_value="/usr/bin/git"):
                self.assertFalse(is_serverless_mode())
                self.assertFalse(should_use_github_archive())
                self.assertEqual(
                    get_runtime_features(),
                    {
                        "background_jobs": True,
                        "local_paths": True,
                        "git_clone_mode": "full_git",
                    },
                )

    def test_vercel_env_enables_serverless_mode(self) -> None:
        with patch.dict(os.environ, {"VERCEL": "1"}, clear=True):
            self.assertTrue(is_serverless_mode())
            self.assertTrue(should_use_github_archive())
            self.assertEqual(
                get_runtime_features(),
                {
                    "background_jobs": False,
                    "local_paths": False,
                    "git_clone_mode": "github_api",
                },
            )

    def test_missing_git_binary_triggers_archive_mode_locally(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with patch("app.api.runtime.shutil.which", return_value=None):
                self.assertFalse(is_serverless_mode())
                self.assertTrue(should_use_github_archive())
                self.assertEqual(get_runtime_features()["git_clone_mode"], "github_api")


class TestSafeTarballExtraction(unittest.TestCase):
    """Tests for archive path traversal, symlink, size, file-count, and budget guards."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_extracts_valid_files_and_skips_symlinks_and_hardlinks(self) -> None:
        archive_path = _write_tar_gz(
            self.root / "repo.tar.gz",
            [
                ("owner-repo-abc123/", b"", "dir"),
                ("owner-repo-abc123/pkg/core.py", "def ok():\n    return 1\n", "file"),
                ("owner-repo-abc123/evil_sym", "/etc/passwd", "symlink"),
                ("owner-repo-abc123/evil_hard", "pkg/core.py", "hardlink"),
            ],
        )
        dest = self.root / "out"
        stats = safe_extract_tarball(archive_path, dest)

        self.assertEqual(stats["extracted_files"], 1)
        self.assertEqual(stats["skipped_links"], 2)
        self.assertTrue((dest / "pkg" / "core.py").exists())
        self.assertFalse((dest / "evil_sym").exists())
        self.assertFalse((dest / "evil_hard").exists())

    def test_rejects_path_traversal_and_absolute_paths(self) -> None:
        for bad_name in (
            "owner-repo-abc/../../escape.py",
            "/etc/passwd",
            "owner-repo-abc/sub\\escape.py",
        ):
            with self.subTest(bad_name=bad_name):
                archive_path = _write_tar_gz(
                    self.root / "bad.tar.gz",
                    [(bad_name, "boom", "file")],
                )
                with self.assertRaises(GitHubCloneError) as ctx:
                    safe_extract_tarball(archive_path, self.root / "out_bad")
                self.assertEqual(ctx.exception.code, "ARCHIVE_UNSAFE_PATH")

    def test_enforces_file_count_and_size_limits(self) -> None:
        too_many = _write_tar_gz(
            self.root / "many.tar.gz",
            [
                ("wrap/a.py", "1", "file"),
                ("wrap/b.py", "2", "file"),
                ("wrap/c.py", "3", "file"),
            ],
        )
        with self.assertRaises(GitHubCloneError) as ctx:
            safe_extract_tarball(
                too_many,
                self.root / "out_many",
                limits=ArchiveLimits(max_extracted_files=2),
            )
        self.assertEqual(ctx.exception.code, "GITHUB_ARCHIVE_LIMIT_EXCEEDED")
        self.assertEqual(ctx.exception.status_code, 413)

        too_large = _write_tar_gz(
            self.root / "large.tar.gz",
            [("wrap/big.py", "x" * 200, "file")],
        )
        with self.assertRaises(GitHubCloneError) as ctx_size:
            safe_extract_tarball(
                too_large,
                self.root / "out_large",
                limits=ArchiveLimits(max_single_file_bytes=50),
            )
        self.assertEqual(ctx_size.exception.code, "GITHUB_ARCHIVE_LIMIT_EXCEEDED")

        too_much_total = _write_tar_gz(
            self.root / "total.tar.gz",
            [
                ("wrap/one.py", "a" * 60, "file"),
                ("wrap/two.py", "b" * 60, "file"),
            ],
        )
        with self.assertRaises(GitHubCloneError) as ctx_total:
            safe_extract_tarball(
                too_much_total,
                self.root / "out_total",
                limits=ArchiveLimits(max_extracted_bytes=100),
            )
        self.assertEqual(ctx_total.exception.code, "GITHUB_ARCHIVE_LIMIT_EXCEEDED")

    def test_enforces_execution_budget_timeout(self) -> None:
        archive_path = _write_tar_gz(
            self.root / "budget.tar.gz",
            [("wrap/a.py", "x = 1\n", "file")],
        )
        with self.assertRaises(GitHubCloneError) as ctx:
            safe_extract_tarball(
                archive_path,
                self.root / "out_budget",
                deadline=time.monotonic() - 1.0,
            )
        self.assertEqual(ctx.exception.code, "GITHUB_CLONE_TIMEOUT")
        self.assertEqual(ctx.exception.status_code, 504)


class TestGitHubRedirectAndSecretScrubbing(unittest.TestCase):
    """Tests for SSRF redirect guard and token scrubbing."""

    def test_redirect_handler_blocks_untrusted_hosts_and_strips_auth(self) -> None:
        handler = _SafeGitHubRedirectHandler()
        req = Request(
            "https://api.github.com/repos/o/r/tarball",
            headers={"Authorization": "Bearer ghp_secret123"},
        )

        with self.assertRaises(GitHubCloneError) as ctx:
            handler.redirect_request(
                req, None, 302, "Found", {}, "https://evil.example.com/payload.tar.gz"
            )
        self.assertEqual(ctx.exception.code, "GITHUB_UNSAFE_REDIRECT")

        with self.assertRaises(GitHubCloneError):
            handler.redirect_request(
                req, None, 302, "Found", {}, "http://codeload.github.com/o/r/tar.gz"
            )

        redirected = handler.redirect_request(
            req, None, 302, "Found", {}, "https://codeload.github.com/o/r/legacy.tar.gz"
        )
        assert redirected is not None
        self.assertIsNone(redirected.get_header("Authorization"))

    def test_scrubs_github_tokens_and_bearer_headers(self) -> None:
        raw = "Failed with Bearer ghp_abc123XYZ and github_pat_secret999"
        scrubbed = _scrub_secrets(raw)
        self.assertNotIn("ghp_abc123XYZ", scrubbed)
        self.assertNotIn("github_pat_secret999", scrubbed)


class TestGitHubApiEvolutionFallback(unittest.TestCase):
    """Tests for GitHub REST API commit history fallback."""

    def setUp(self) -> None:
        self.spec = GitHubRepoSpec(
            owner="octocat",
            repo="demo",
            display_url="https://github.com/octocat/demo",
            clone_url="https://github.com/octocat/demo.git",
        )

    def test_builds_evolution_report_with_optional_commit_stats(self) -> None:
        list_payload = [
            {
                "sha": "2222222222222222222222222222222222222222",
                "commit": {
                    "message": "Update core\n\nMore details",
                    "author": {
                        "name": "Alice",
                        "email": "alice@example.com",
                        "date": "2026-08-02T10:00:00Z",
                    },
                },
                "parents": [{"sha": "1111111111111111111111111111111111111111"}],
            },
            {
                "sha": "1111111111111111111111111111111111111111",
                "commit": {
                    "message": "Initial commit",
                    "author": {
                        "name": "Alice",
                        "email": "alice@example.com",
                        "date": "2026-08-01T10:00:00Z",
                    },
                },
                "parents": [],
            },
        ]
        detail_2 = {
            "stats": {"additions": 3, "deletions": 1},
            "files": [{"filename": "core.py", "additions": 3, "deletions": 1}],
        }
        detail_1 = {
            "stats": {"additions": 5, "deletions": 0},
            "files": [{"filename": "core.py", "additions": 5, "deletions": 0}],
        }

        def fake_fetch_json(url: str, _deadline: float):
            if url.endswith("2222222222222222222222222222222222222222"):
                return detail_2
            if url.endswith("1111111111111111111111111111111111111111"):
                return detail_1
            return list_payload

        with patch("app.api.github_archive._fetch_json", side_effect=fake_fetch_json):
            report = fetch_github_evolution(
                self.spec,
                hotspot_min_commits=2,
                hotspot_frequency_threshold=0.5,
                limits=ArchiveLimits(api_max_commits=20, api_detail_commits=2),
            )

        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["repository_path"], "https://github.com/octocat/demo")
        self.assertEqual(report["total_commits"], 2)
        self.assertEqual(report["total_additions"], 8)
        self.assertEqual(report["total_deletions"], 1)
        self.assertEqual(report["total_churn"], 9)
        self.assertEqual(report["commits"][0]["summary"], "Initial commit")
        self.assertEqual(report["hotspots"][0]["file_path"], "core.py")
        self.assertEqual(len(report["contributors"]), 1)
        self.assertEqual(len(report["timeline"]), 2)
        self.assertTrue(len(report["limitations"]) > 0)

    def test_handles_rate_limit_and_empty_repo(self) -> None:
        rate_err = HTTPError(
            "https://api.github.com/repos/octocat/demo/commits",
            403,
            "rate limit exceeded",
            {},
            None,
        )
        self.addCleanup(rate_err.close)
        with patch("app.api.github_archive._fetch_json", side_effect=rate_err):
            limited = fetch_github_evolution(self.spec)
        self.assertEqual(limited["status"], "error")
        self.assertEqual(limited["error"]["type"], "GitHubRateLimited")

        empty_err = HTTPError(
            "https://api.github.com/repos/octocat/demo/commits",
            409,
            "Git Repository is empty.",
            {},
            None,
        )
        self.addCleanup(empty_err.close)
        with patch("app.api.github_archive._fetch_json", side_effect=empty_err):
            empty = fetch_github_evolution(self.spec)
        self.assertEqual(empty["status"], "no_history")
        self.assertEqual(empty["error"]["type"], "NoGitHistory")


class TestServerlessEndpointsAndVercelConfig(unittest.TestCase):
    """End-to-end checks for serverless API behavior, entrypoint, and vercel.json."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def test_api_index_imports_without_git_executable_on_path(self) -> None:
        env = dict(os.environ)
        env["PATH"] = ""
        env["VERCEL"] = "1"
        env.pop("GIT_PYTHON_REFRESH", None)

        repo_root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from api.index import app; assert type(app).__name__ == 'FastAPI'",
            ],
            cwd=repo_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"Importing api.index failed without git on PATH:\n{proc.stderr}",
        )

    def test_vercel_entrypoint_and_config(self) -> None:
        self.assertIsInstance(vercel_app, FastAPI)

        repo_root = Path(__file__).resolve().parent.parent
        vercel_json = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
        self.assertEqual(vercel_json["outputDirectory"], "frontend/dist")
        self.assertIn("api/index.py", vercel_json["functions"])
        sources = [rule["source"] for rule in vercel_json["rewrites"]]
        self.assertIn("/api/(.*)", sources)
        self.assertIn("/health", sources)

        python_version = (repo_root / ".python-version").read_text(encoding="utf-8").strip()
        self.assertEqual(python_version, "3.12")

    def test_serverless_mode_guards_jobs_and_local_paths_and_runs_archive_analysis(self) -> None:
        sample_tar = _write_tar_gz(
            self.root / "sample.tar.gz",
            [
                ("octocat-demo-sha/", b"", "dir"),
                ("octocat-demo-sha/app.py", "def run(x):\n    if x:\n        return x\n    return 0\n", "file"),
            ],
        )

        def fake_download(_spec, archive_path: Path, _limits, _deadline):
            archive_path.write_bytes(sample_tar.read_bytes())

        fake_evo = {
            "repository_path": "https://github.com/octocat/demo",
            "status": "ok",
            "rev": "HEAD",
            "total_commits": 1,
            "total_files_seen": 0,
            "total_additions": 0,
            "total_deletions": 0,
            "total_churn": 0,
            "hotspot_settings": {
                "min_commits": 3,
                "frequency_threshold": 0.5,
                "std_multiplier": 1.5,
                "statistical_threshold": None,
            },
            "commits": [],
            "most_modified_files": [],
            "file_metrics": [],
            "contributors": [],
            "timeline": [],
            "hotspots": [],
            "limitations": [],
            "error": None,
        }

        before_tmp = {p.name for p in Path(tempfile.gettempdir()).glob("codedna_gh_*")}
        with patch.dict(os.environ, {"VERCEL": "1"}, clear=False):
            serverless_app = create_app()
            with TestClient(serverless_app) as client:
                health = client.get("/health")
                self.assertEqual(health.status_code, 200)
                self.assertEqual(
                    health.json()["features"],
                    {
                        "background_jobs": False,
                        "local_paths": False,
                        "git_clone_mode": "github_api",
                    },
                )

                # Background jobs return explicit 501 in serverless mode.
                for method, path, body in (
                    ("POST", "/api/v1/jobs", {"repository_path": "https://github.com/octocat/demo"}),
                    ("GET", "/api/v1/jobs", None),
                    ("GET", "/api/v1/jobs/abc", None),
                    ("GET", "/api/v1/jobs/abc/result", None),
                ):
                    resp = (
                        client.post(path, json=body)
                        if method == "POST"
                        else client.get(path)
                    )
                    self.assertEqual(resp.status_code, 501)
                    self.assertEqual(
                        resp.json()["error"]["code"], "JOB_MODE_UNAVAILABLE_SERVERLESS"
                    )

                # Local paths return explicit 400 in serverless mode.
                local_res = client.post("/api/v1/analyze", json={"repository_path": "."})
                self.assertEqual(local_res.status_code, 400)
                self.assertEqual(
                    local_res.json()["error"]["code"],
                    "LOCAL_PATHS_UNSUPPORTED_ON_SERVERLESS",
                )

                # Public GitHub URL runs archive + REST API fallback and cleans /tmp.
                with (
                    patch("app.api.github_archive._download_tarball", side_effect=fake_download),
                    patch("app.api.service.fetch_github_evolution", return_value=fake_evo),
                ):
                    gh_res = client.post(
                        "/api/v1/analyze",
                        json={"repository_path": "https://github.com/octocat/demo"},
                    )
                self.assertEqual(gh_res.status_code, 200)
                payload = gh_res.json()
                self.assertEqual(payload["repository_path"], "https://github.com/octocat/demo")
                self.assertEqual(payload["summary"]["total_files"], 1)
                self.assertEqual(payload["summary"]["python_files"], 1)
                self.assertEqual(payload["summary"]["total_commits"], 1)
                self.assertNotIn("codedna_gh_", json.dumps(payload))

        after_tmp = {p.name for p in Path(tempfile.gettempdir()).glob("codedna_gh_*")}
        self.assertEqual(after_tmp - before_tmp, set())


if __name__ == "__main__":
    unittest.main()
