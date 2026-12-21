"""Integration and unit tests for the CodeDNA FastAPI backend (Module 6)."""

from __future__ import annotations

from datetime import datetime, timezone
import errno
import os
from pathlib import Path
import tempfile
import textwrap
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from git import Actor, Repo

from app.api import AnalysisOrchestrator, JobStore, parse_allowed_roots
from app.main import create_app


def _write_file(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _commit(
    repo: Repo,
    files: dict[str, str],
    message: str,
    timestamp: datetime,
    author_name: str = "Alice",
    author_email: str = "alice@example.com",
) -> None:
    work_tree = Path(repo.working_tree_dir)  # type: ignore[arg-type]
    for rel_path, content in files.items():
        _write_file(work_tree / rel_path, content)
        repo.index.add([rel_path])
    actor = Actor(author_name, author_email)
    repo.index.commit(
        message,
        author=actor,
        committer=actor,
        author_date=timestamp,
        commit_date=timestamp,
    )


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        if response.status_code == 200:
            data = response.json()
            if data["status"] in {"completed", "failed"}:
                return data
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not reach terminal state within {timeout}s.")


class TestCodeDNAApi(unittest.TestCase):
    """End-to-end tests for FastAPI routes, orchestration, validation, and jobs."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

        self.repo_dir = self.root / "sample_repo"
        self.repo_dir.mkdir()
        self.repo = Repo.init(self.repo_dir)
        self.addCleanup(self.repo.close)

        _commit(
            self.repo,
            {
                "pkg/__init__.py": "from .core import run\n",
                "pkg/utils.py": "def double(x):\n    return x * 2\n",
                "pkg/core.py": textwrap.dedent(
                    """\
                    import json
                    from .utils import double

                    def run(value):
                        if value > 0:
                            return double(value)
                        return 0
                    """
                ),
                "broken.py": "def oops(:\n    pass\n",
                "README.md": "# Sample\n",
            },
            "Initial commit",
            datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc),
        )
        _commit(
            self.repo,
            {
                "pkg/core.py": textwrap.dedent(
                    """\
                    import json
                    from .utils import double

                    def run(value):
                        if value > 10:
                            return double(value) + 1
                        if value > 0:
                            return double(value)
                        return 0
                    """
                ),
            },
            "Handle large values",
            datetime(2026, 5, 2, 10, 0, tzinfo=timezone.utc),
        )

        # Create a non-Git directory to test partial failure handling.
        self.plain_repo = self.root / "plain_repo"
        _write_file(self.plain_repo / "app.py", "def hello():\n    return 'hi'\n")

        self.app = create_app(allowed_roots=None, max_workers=2, max_jobs=10)
        self.client_cm = TestClient(self.app, raise_server_exceptions=False)
        self.client = self.client_cm.__enter__()
        self.addCleanup(self.client_cm.__exit__, None, None, None)

    def test_health_and_openapi_schema(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(
            health.json(),
            {
                "status": "ok",
                "service": "CodeDNA API",
                "version": "1.0.0",
                "features": {
                    "background_jobs": True,
                    "local_paths": True,
                    "git_clone_mode": "full_git",
                },
            },
        )

        openapi = self.client.get("/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        paths = openapi.json()["paths"]
        for expected in (
            "/health",
            "/api/v1/analyze",
            "/api/v1/scan",
            "/api/v1/complexity",
            "/api/v1/dependencies",
            "/api/v1/evolution",
            "/api/v1/debt",
            "/api/v1/jobs",
            "/api/v1/jobs/{job_id}",
            "/api/v1/jobs/{job_id}/result",
        ):
            self.assertIn(expected, paths)

    def test_cors_allows_local_react_origin(self) -> None:
        response = self.client.options(
            "/api/v1/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "http://localhost:5173",
        )

    def test_full_analyze_returns_all_modules_and_relative_paths(self) -> None:
        response = self.client.post(
            "/api/v1/analyze",
            json={
                "repository_path": str(self.repo_dir),
                "complexity": {"complexity_threshold": 2, "long_function_threshold": 5},
                "dependencies": {"high_connectivity_threshold": 2},
                "evolution": {"hotspot_min_commits": 2, "hotspot_frequency_threshold": 0.5},
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["schema_version"], "1.0")
        self.assertEqual(body["repository_path"], str(self.repo_dir))
        self.assertEqual(
            body["modules_executed"],
            ["scan", "complexity", "dependencies", "evolution", "debt"],
        )

        summary = body["summary"]
        self.assertEqual(summary["total_files"], 5)
        self.assertEqual(summary["python_files"], 4)
        self.assertEqual(summary["total_commits"], 2)
        self.assertEqual(summary["git_status"], "ok")
        self.assertEqual(summary["hotspots"], 1)
        self.assertIsNotNone(summary["debt_score"])
        self.assertIsNotNone(summary["debt_grade"])

        # Partial syntax error in broken.py should not fail the request.
        self.assertEqual(body["complexity"]["error_files"], 1)
        self.assertEqual(body["dependencies"]["error_files"], 1)
        self.assertEqual(body["debt"]["error_files"], 1)

        # File paths inside complexity and debt payloads must be repo-relative POSIX paths.
        root_prefix = str(self.repo_dir)
        for item in body["complexity"]["files"]:
            self.assertFalse(item["file_path"].startswith(root_prefix))
        for item in body["debt"]["findings"]:
            self.assertFalse(item["file_path"].startswith(root_prefix))

        # json unused import should be flagged heuristically.
        self.assertTrue(
            any(
                f["category"] == "unused_import" and f["symbol"] == "json"
                for f in body["debt"]["findings"]
            )
        )

    def test_analyze_module_subset_and_without_file_details(self) -> None:
        response = self.client.post(
            "/api/v1/analyze",
            json={
                "repository_path": str(self.repo_dir),
                "include_modules": ["scan", "complexity", "scan"],
                "include_file_details": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["modules_executed"], ["scan", "complexity"])
        self.assertIsNotNone(body["scan"])
        self.assertIsNotNone(body["complexity"])
        self.assertIsNone(body["dependencies"])
        self.assertIsNone(body["evolution"])
        self.assertIsNone(body["debt"])

        self.assertNotIn("files", body["scan"])
        self.assertNotIn("folders", body["scan"])
        self.assertNotIn("files", body["complexity"])
        self.assertEqual(body["summary"]["total_files"], 5)
        self.assertIsNone(body["summary"]["total_commits"])

    def test_partial_failure_non_git_repo_still_returns_200(self) -> None:
        response = self.client.post(
            "/api/v1/analyze",
            json={"repository_path": str(self.plain_repo)},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["summary"]["total_files"], 1)
        self.assertEqual(body["summary"]["git_status"], "invalid_repository")
        self.assertEqual(body["evolution"]["status"], "invalid_repository")
        self.assertIsNotNone(body["evolution"]["error"])
        self.assertEqual(body["complexity"]["analyzed_files"], 1)
        self.assertEqual(body["debt"]["analyzed_files"], 1)

    def test_individual_module_endpoints(self) -> None:
        scan_res = self.client.post(
            "/api/v1/scan", json={"repository_path": str(self.repo_dir)}
        )
        self.assertEqual(scan_res.status_code, 200)
        self.assertEqual(scan_res.json()["total_files"], 5)

        comp_res = self.client.post(
            "/api/v1/complexity",
            json={
                "repository_path": str(self.repo_dir),
                "include_file_details": False,
            },
        )
        self.assertEqual(comp_res.status_code, 200)
        self.assertNotIn("files", comp_res.json())

        dep_res = self.client.post(
            "/api/v1/dependencies",
            json={
                "repository_path": str(self.repo_dir),
                "include_file_details": False,
            },
        )
        self.assertEqual(dep_res.status_code, 200)
        self.assertEqual(dep_res.json()["graph"]["edge_count"], 2)

        evo_res = self.client.post(
            "/api/v1/evolution",
            json={"repository_path": str(self.repo_dir)},
        )
        self.assertEqual(evo_res.status_code, 200)
        self.assertEqual(evo_res.json()["total_commits"], 2)

        debt_res = self.client.post(
            "/api/v1/debt",
            json={"repository_path": str(self.repo_dir)},
        )
        self.assertEqual(debt_res.status_code, 200)
        self.assertIn("debt_score", debt_res.json())

    def test_validation_errors_return_422_envelope(self) -> None:
        invalid_payloads = [
            {"repository_path": "   "},
            {"repository_path": str(self.repo_dir), "unknown_field": True},
            {"repository_path": str(self.repo_dir), "include_modules": []},
            {
                "repository_path": str(self.repo_dir),
                "debt": {"complexity_threshold": 20, "high_complexity_threshold": 10},
            },
            {
                "repository_path": str(self.repo_dir),
                "evolution": {"hotspot_frequency_threshold": 1.5},
            },
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post("/api/v1/analyze", json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")

    def test_path_permission_and_unexpected_errors(self) -> None:
        missing = self.client.post(
            "/api/v1/analyze",
            json={"repository_path": str(self.root / "does_not_exist")},
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()["error"]["code"], "INVALID_REPOSITORY_PATH")

        file_path = self.repo_dir / "README.md"
        not_dir = self.client.post(
            "/api/v1/scan",
            json={"repository_path": str(file_path)},
        )
        self.assertEqual(not_dir.status_code, 400)
        self.assertEqual(not_dir.json()["error"]["code"], "INVALID_REPOSITORY_PATH")

        with patch(
            "app.scanner.repository_scanner.os.scandir",
            side_effect=PermissionError(errno.EACCES, "Permission denied", str(self.repo_dir)),
        ):
            denied = self.client.post(
                "/api/v1/scan",
                json={"repository_path": str(self.repo_dir)},
            )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()["error"]["code"], "REPOSITORY_PERMISSION_DENIED")

        with patch.object(
            AnalysisOrchestrator,
            "run_scan",
            side_effect=RuntimeError("sensitive internal detail"),
        ):
            boom = self.client.post(
                "/api/v1/scan",
                json={"repository_path": str(self.repo_dir)},
            )
        self.assertEqual(boom.status_code, 500)
        self.assertEqual(boom.json()["error"]["code"], "INTERNAL_SERVER_ERROR")
        self.assertNotIn("sensitive internal detail", boom.text)

    def test_allowed_roots_restriction(self) -> None:
        allowed_dir = self.root / "allowed_workspace"
        inside_repo = allowed_dir / "inside"
        _write_file(inside_repo / "main.py", "x = 1\n")

        restricted_app = create_app(allowed_roots=[allowed_dir])
        with TestClient(restricted_app) as restricted_client:
            blocked = restricted_client.post(
                "/api/v1/analyze",
                json={"repository_path": str(self.plain_repo)},
            )
            self.assertEqual(blocked.status_code, 403)
            self.assertEqual(
                blocked.json()["error"]["code"], "REPOSITORY_PATH_NOT_ALLOWED"
            )

            blocked_evo = restricted_client.post(
                "/api/v1/evolution",
                json={"repository_path": str(self.repo_dir)},
            )
            self.assertEqual(blocked_evo.status_code, 403)

            allowed = restricted_client.post(
                "/api/v1/analyze",
                json={
                    "repository_path": str(inside_repo),
                    "include_modules": ["scan"],
                },
            )
            self.assertEqual(allowed.status_code, 200)

        raw_env = f"{allowed_dir}{os.pathsep}{self.repo_dir}"
        parsed = parse_allowed_roots(raw_env)
        self.assertEqual(parsed, (allowed_dir.resolve(), self.repo_dir.resolve()))

    def test_background_job_lifecycle_and_errors(self) -> None:
        submit = self.client.post(
            "/api/v1/jobs",
            json={"repository_path": str(self.repo_dir)},
        )
        self.assertEqual(submit.status_code, 202)
        job_id = submit.json()["job_id"]

        final_status = _wait_for_job(self.client, job_id)
        self.assertEqual(final_status["status"], "completed")
        self.assertEqual(final_status["stage"], "completed")
        self.assertIsNone(final_status["error"])

        result_resp = self.client.get(f"/api/v1/jobs/{job_id}/result")
        self.assertEqual(result_resp.status_code, 200)
        self.assertEqual(result_resp.json()["summary"]["total_files"], 5)

        listing = self.client.get("/api/v1/jobs?limit=5")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()[0]["job_id"], job_id)

        missing_status = self.client.get("/api/v1/jobs/does-not-exist")
        self.assertEqual(missing_status.status_code, 404)
        self.assertEqual(missing_status.json()["error"]["code"], "JOB_NOT_FOUND")

        missing_result = self.client.get("/api/v1/jobs/does-not-exist/result")
        self.assertEqual(missing_result.status_code, 404)

        bad_submit = self.client.post(
            "/api/v1/jobs",
            json={"repository_path": str(self.root / "missing_repo")},
        )
        self.assertEqual(bad_submit.status_code, 202)
        bad_job_id = bad_submit.json()["job_id"]
        bad_status = _wait_for_job(self.client, bad_job_id)
        self.assertEqual(bad_status["status"], "failed")
        self.assertEqual(bad_status["error"]["code"], "INVALID_REPOSITORY_PATH")

        bad_result = self.client.get(f"/api/v1/jobs/{bad_job_id}/result")
        self.assertEqual(bad_result.status_code, 409)
        self.assertEqual(bad_result.json()["error"]["code"], "JOB_NOT_READY")

    def test_job_result_returns_409_while_running_and_evicts_old_jobs(self) -> None:
        gate = threading.Event()
        started = threading.Event()

        def slow_run_analysis(request, on_stage=None):
            if on_stage is not None:
                on_stage("scanning")
            started.set()
            gate.wait(timeout=2.0)
            return original_run(request, on_stage=on_stage)

        orchestrator = AnalysisOrchestrator()
        original_run = orchestrator.run_analysis
        store = JobStore(orchestrator=orchestrator, max_workers=1, max_jobs=2)
        self.addCleanup(store.shutdown, True)

        from app.api.schemas import AnalysisRequest

        with patch.object(orchestrator, "run_analysis", side_effect=slow_run_analysis):
            submitted = store.submit(
                AnalysisRequest(
                    repository_path=str(self.plain_repo),
                    include_modules=["scan"],
                )
            )
            self.assertTrue(started.wait(timeout=2.0))
            in_flight = store.get_status(submitted.job_id)
            self.assertEqual(in_flight.status, "running")
            self.assertEqual(in_flight.stage, "scanning")

            from app.api import JobNotReadyError

            with self.assertRaises(JobNotReadyError):
                store.get_result(submitted.job_id)
            gate.set()

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if store.get_status(submitted.job_id).status == "completed":
                break
            time.sleep(0.01)

        # Submit two more quick jobs; max_jobs=2 should evict the oldest completed job.
        second = store.submit(
            AnalysisRequest(repository_path=str(self.plain_repo), include_modules=["scan"])
        )
        third = store.submit(
            AnalysisRequest(repository_path=str(self.plain_repo), include_modules=["scan"])
        )
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if (
                store.get_status(second.job_id).status == "completed"
                and store.get_status(third.job_id).status == "completed"
            ):
                break
            time.sleep(0.01)

        remaining_ids = [job.job_id for job in store.list_jobs(limit=10)]
        self.assertEqual(len(remaining_ids), 2)
        self.assertNotIn(submitted.job_id, remaining_ids)


if __name__ == "__main__":
    unittest.main()
