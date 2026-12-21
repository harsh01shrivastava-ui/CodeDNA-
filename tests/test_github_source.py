"""Unit and integration tests for direct public GitHub URL analysis (mocked Git)."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from git import Actor, GitCommandError, Repo

from app.api import (
    AnalysisOrchestrator,
    GitHubCloneError,
    InvalidGitHubUrlError,
    cloned_github_repository,
    is_remote_url_input,
    validate_github_url,
)
from app.api.github_source import _build_safe_git_env, _sanitize_error_message
from app.main import create_app


def _build_local_fixture_repo(target_dir: Path) -> Repo:
    """Create a small real Git repo inside ``target_dir`` to simulate a clone."""
    target_dir.mkdir(parents=True, exist_ok=True)
    repo = Repo.init(target_dir)
    (target_dir / "pkg").mkdir(parents=True, exist_ok=True)
    (target_dir / "pkg" / "__init__.py").write_text("from .core import add\n", encoding="utf-8")
    (target_dir / "pkg" / "core.py").write_text(
        "def add(a, b):\n    if a > 0:\n        return a + b\n    return b\n",
        encoding="utf-8",
    )
    repo.index.add(["pkg/__init__.py", "pkg/core.py"])
    actor = Actor("Alice", "alice@example.com")
    ts = datetime(2026, 7, 1, 10, 0, tzinfo=timezone.utc)
    repo.index.commit(
        "Initial fixture commit",
        author=actor,
        committer=actor,
        author_date=ts,
        commit_date=ts,
    )
    return repo


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        if response.status_code == 200:
            data = response.json()
            if data["status"] in {"completed", "failed"}:
                return data
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not complete within {timeout}s.")


class TestGitHubUrlValidation(unittest.TestCase):
    """Tests for strict public GitHub HTTPS URL validation and helpers."""

    def test_accepts_valid_github_urls(self) -> None:
        cases = [
            ("https://github.com/octocat/hello-world", "octocat", "hello-world"),
            ("https://github.com/octocat/hello-world.git", "octocat", "hello-world"),
            ("https://github.com/octocat/hello-world/", "octocat", "hello-world"),
            ("https://github.com/my-org/my_repo.py.git", "my-org", "my_repo.py"),
            ("https://github.com:443/octocat/demo", "octocat", "demo"),
        ]
        for raw_url, owner, repo in cases:
            with self.subTest(raw_url=raw_url):
                spec = validate_github_url(raw_url)
                self.assertEqual(spec.owner, owner)
                self.assertEqual(spec.repo, repo)
                self.assertEqual(spec.display_url, f"https://github.com/{owner}/{repo}")
                self.assertEqual(spec.clone_url, f"https://github.com/{owner}/{repo}.git")
                self.assertTrue(is_remote_url_input(raw_url))

    def test_rejects_invalid_and_unsafe_urls(self) -> None:
        bad_urls = [
            "",
            "   ",
            "-upload-pack=evil",
            "http://github.com/octocat/hello-world",
            "ssh://git@github.com/octocat/hello-world.git",
            "git@github.com:octocat/hello-world.git",
            "file:///etc/passwd",
            "https://gitlab.com/octocat/hello-world",
            "https://github.com.evil.com/octocat/hello-world",
            "https://user:secret@github.com/octocat/hello-world",
            "https://token@github.com/octocat/hello-world",
            "https://github.com:8443/octocat/hello-world",
            "https://github.com/octocat/hello-world?tab=readme",
            "https://github.com/octocat/hello-world#readme",
            "https://github.com/octocat/hello-world/tree/main",
            "https://github.com/octocat/..",
            "https://github.com/octocat/.git",
            "https://github.com/octocat/repo..name",
            "https://github.com/octocat/hello\\world",
            "https://github.com/octocat/hello world",
            "https://github.com/onlyowner",
            "https://github.com//octocat/repo",
        ]
        for bad_url in bad_urls:
            with self.subTest(bad_url=bad_url):
                with self.assertRaises(InvalidGitHubUrlError):
                    validate_github_url(bad_url)

    def test_local_paths_are_not_treated_as_remote_urls(self) -> None:
        self.assertFalse(is_remote_url_input("."))
        self.assertFalse(is_remote_url_input("/Users/dev/project"))
        self.assertFalse(is_remote_url_input("relative/path"))

    def test_safe_env_and_credential_scrubbing(self) -> None:
        with patch.dict(
            os.environ,
            {"GH_TOKEN": "ghp_secret", "GITHUB_TOKEN": "ghs_secret"},
            clear=False,
        ):
            env = _build_safe_git_env(60)
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(env["GIT_ASKPASS"], "")
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)

        scrubbed = _sanitize_error_message(
            "fatal: unable to access 'https://user:supersecret@github.com/a/b.git/'"
        )
        self.assertNotIn("supersecret", scrubbed)
        self.assertIn("https://***@github.com/a/b.git/", scrubbed)


class TestGitHubCloningAndApi(unittest.TestCase):
    """Tests for temp-dir lifecycle, error mapping, sync/job APIs, and local regression."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

        self.local_repo = self.root / "local_only"
        self.local_repo.mkdir()
        (self.local_repo / "main.py").write_text("print('local')\n", encoding="utf-8")

    def test_cloned_context_exists_during_analysis_and_cleans_up(self) -> None:
        captured_temp_root: list[Path] = []
        captured_kwargs: dict = {}

        def fake_clone_from(url, to_path, **kwargs):
            captured_kwargs["url"] = url
            captured_kwargs.update(kwargs)
            return _build_local_fixture_repo(Path(to_path))

        with patch("app.api.github_source.Repo.clone_from", side_effect=fake_clone_from):
            with cloned_github_repository("https://github.com/octocat/hello-world") as (
                spec,
                clone_path,
            ):
                captured_temp_root.append(clone_path.parent)
                self.assertEqual(spec.display_url, "https://github.com/octocat/hello-world")
                self.assertTrue(clone_path.exists())
                self.assertTrue((clone_path / "pkg" / "core.py").exists())

        self.assertEqual(captured_kwargs["url"], "https://github.com/octocat/hello-world.git")
        self.assertFalse(captured_kwargs["allow_unsafe_protocols"])
        self.assertFalse(captured_kwargs["allow_unsafe_options"])
        self.assertFalse(captured_temp_root[0].exists())

    def test_cleanup_runs_even_when_analysis_raises(self) -> None:
        captured_temp_root: list[Path] = []

        def fake_clone_from(_url, to_path, **_kwargs):
            return _build_local_fixture_repo(Path(to_path))

        with patch("app.api.github_source.Repo.clone_from", side_effect=fake_clone_from):
            with self.assertRaises(RuntimeError):
                with cloned_github_repository("https://github.com/octocat/fail-midway") as (
                    _spec,
                    clone_path,
                ):
                    captured_temp_root.append(clone_path.parent)
                    self.assertTrue(clone_path.exists())
                    raise RuntimeError("boom during analysis")

        self.assertEqual(len(captured_temp_root), 1)
        self.assertFalse(captured_temp_root[0].exists())

    def test_clone_error_classification_and_cleanup(self) -> None:
        cases = [
            (
                "fatal: repository 'https://github.com/a/b.git/' not found",
                "GITHUB_REPOSITORY_NOT_FOUND",
                404,
            ),
            (
                "fatal: unable to access: Could not resolve host: github.com",
                "GITHUB_NETWORK_ERROR",
                502,
            ),
            (
                "error: RPC failed; curl 28 Operation too slow",
                "GITHUB_CLONE_TIMEOUT",
                504,
            ),
            (
                "fatal: bad object https://alice:secret@github.com/a/b.git",
                "GITHUB_CLONE_FAILED",
                502,
            ),
        ]

        for stderr_msg, expected_code, expected_status in cases:
            with self.subTest(expected_code=expected_code):
                temp_roots: list[Path] = []

                def failing_clone(_url, to_path, _msg=stderr_msg, **_kwargs):
                    dest = Path(to_path)
                    dest.mkdir(parents=True, exist_ok=True)
                    temp_roots.append(dest.parent)
                    raise GitCommandError("git clone", 128, stderr=_msg)

                with patch("app.api.github_source.Repo.clone_from", side_effect=failing_clone):
                    with self.assertRaises(GitHubCloneError) as ctx:
                        with cloned_github_repository("https://github.com/a/b"):
                            pass

                self.assertEqual(ctx.exception.code, expected_code)
                self.assertEqual(ctx.exception.status_code, expected_status)
                self.assertNotIn("secret", str(ctx.exception))
                self.assertFalse(temp_roots[0].exists())

    def test_sync_and_background_api_with_github_url_and_allowed_roots(self) -> None:
        seen_temp_roots: list[Path] = []
        observed_stages: list[str] = []

        def fake_clone_from(_url, to_path, **_kwargs):
            dest = Path(to_path)
            seen_temp_roots.append(dest.parent)
            return _build_local_fixture_repo(dest)

        allowed_dir = self.root / "allowed_only"
        allowed_dir.mkdir()
        app = create_app(allowed_roots=[allowed_dir])

        with patch("app.api.github_source.Repo.clone_from", side_effect=fake_clone_from):
            with TestClient(app) as client:
                # 1. Local path outside CODEDNA_ALLOWED_ROOTS is still blocked (403).
                blocked = client.post(
                    "/api/v1/analyze",
                    json={"repository_path": str(self.local_repo)},
                )
                self.assertEqual(blocked.status_code, 403)
                self.assertEqual(
                    blocked.json()["error"]["code"], "REPOSITORY_PATH_NOT_ALLOWED"
                )

                # 2. Invalid GitHub URL returns 400 INVALID_GITHUB_URL.
                bad_url = client.post(
                    "/api/v1/scan",
                    json={"repository_path": "https://evil.example.com/org/repo"},
                )
                self.assertEqual(bad_url.status_code, 400)
                self.assertEqual(bad_url.json()["error"]["code"], "INVALID_GITHUB_URL")

                # 3. Sync full analysis with GitHub URL succeeds and hides temp paths.
                sync_res = client.post(
                    "/api/v1/analyze",
                    json={
                        "repository_path": "https://github.com/octocat/demo.git",
                        "include_file_details": True,
                    },
                )
                self.assertEqual(sync_res.status_code, 200)
                body = sync_res.json()
                self.assertEqual(body["repository_path"], "https://github.com/octocat/demo")
                self.assertEqual(
                    body["scan"]["repository_path"], "https://github.com/octocat/demo"
                )
                self.assertEqual(
                    body["dependencies"]["repository_root"],
                    "https://github.com/octocat/demo",
                )
                self.assertEqual(
                    body["evolution"]["repository_path"],
                    "https://github.com/octocat/demo",
                )
                self.assertEqual(body["summary"]["total_files"], 2)
                self.assertEqual(body["summary"]["total_commits"], 1)
                self.assertEqual(body["summary"]["dependency_edges"], 1)
                self.assertFalse(seen_temp_roots[-1].exists())

                # 4. Background job mode runs cloning stage and cleans up after result is saved.
                submit = client.post(
                    "/api/v1/jobs",
                    json={"repository_path": "https://github.com/octocat/demo"},
                )
                self.assertEqual(submit.status_code, 202)
                job_id = submit.json()["job_id"]
                final_status = _wait_for_job(client, job_id)
                self.assertEqual(final_status["status"], "completed")
                self.assertEqual(
                    final_status["repository_path"], "https://github.com/octocat/demo"
                )
                job_result = client.get(f"/api/v1/jobs/{job_id}/result").json()
                self.assertEqual(job_result["summary"]["total_commits"], 1)
                self.assertFalse(seen_temp_roots[-1].exists())

                # 5. Failed background job on invalid URL reports INVALID_GITHUB_URL cleanly.
                bad_job = client.post(
                    "/api/v1/jobs",
                    json={"repository_path": "https://user:pass@github.com/a/b"},
                )
                self.assertEqual(bad_job.status_code, 202)
                bad_status = _wait_for_job(client, bad_job.json()["job_id"])
                self.assertEqual(bad_status["status"], "failed")
                self.assertEqual(bad_status["error"]["code"], "INVALID_GITHUB_URL")

        # Verify stage callback emitted "cloning" first.
        orchestrator = AnalysisOrchestrator(allowed_roots=None)
        with patch("app.api.github_source.Repo.clone_from", side_effect=fake_clone_from):
            from app.api.schemas import AnalysisRequest

            orchestrator.run_analysis(
                AnalysisRequest(
                    repository_path="https://github.com/octocat/demo",
                    include_modules=["scan"],
                ),
                on_stage=observed_stages.append,
            )
        self.assertEqual(observed_stages[0], "cloning")
        self.assertEqual(observed_stages[1], "scanning")
        self.assertTrue(all(not path.exists() for path in seen_temp_roots))

    def test_existing_local_path_analysis_still_works(self) -> None:
        app = create_app(allowed_roots=None)
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/analyze",
                json={"repository_path": str(self.local_repo)},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["repository_path"], str(self.local_repo))
        self.assertEqual(body["summary"]["total_files"], 1)
        self.assertEqual(body["evolution"]["status"], "invalid_repository")


if __name__ == "__main__":
    unittest.main()
