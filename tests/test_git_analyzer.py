"""Unit tests for the CodeDNA GitPython-based Git evolution analyzer."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from git import Actor, Repo

from app.evolution import (
    GitEvolutionAnalyzer,
    KNOWN_LIMITATIONS,
    analyze_git_evolution,
)


def _commit_files(
    repo: Repo,
    files: dict[str, str | bytes],
    message: str,
    author_name: str,
    author_email: str,
    timestamp: datetime,
) -> str:
    work_tree = Path(repo.working_tree_dir)  # type: ignore[arg-type]
    for rel_path, content in files.items():
        full_path = work_tree / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            full_path.write_bytes(content)
        else:
            full_path.write_text(content, encoding="utf-8")
        repo.index.add([rel_path])

    actor = Actor(author_name, author_email)
    commit = repo.index.commit(
        message,
        author=actor,
        committer=actor,
        author_date=timestamp,
        commit_date=timestamp,
    )
    return commit.hexsha


class TestGitEvolutionAnalyzer(unittest.TestCase):
    """Tests for Git history extraction, metrics, hotspots, and error handling."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name).resolve()

    def _init_repo(self, name: str = "repo") -> Repo:
        repo_path = self.root / name
        repo_path.mkdir(parents=True, exist_ok=True)
        repo = Repo.init(repo_path)
        self.addCleanup(repo.close)
        return repo

    def test_invalid_parameters_raise_value_error(self) -> None:
        for bad_int in (0, -1, True, "3"):
            with self.subTest(bad_int=bad_int):
                with self.assertRaises(ValueError):
                    GitEvolutionAnalyzer(top_n_files=bad_int)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    GitEvolutionAnalyzer(hotspot_min_commits=bad_int)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    GitEvolutionAnalyzer(max_commits=bad_int)  # type: ignore[arg-type]

        for bad_freq in (0.0, -0.5, 1.2, True, "0.5"):
            with self.subTest(bad_freq=bad_freq):
                with self.assertRaises(ValueError):
                    GitEvolutionAnalyzer(hotspot_frequency_threshold=bad_freq)  # type: ignore[arg-type]

        for bad_std in (-0.1, True, "1.5"):
            with self.subTest(bad_std=bad_std):
                with self.assertRaises(ValueError):
                    GitEvolutionAnalyzer(hotspot_std_multiplier=bad_std)  # type: ignore[arg-type]

    def test_invalid_repository_paths_return_structured_error(self) -> None:
        regular_file = self.root / "file.txt"
        regular_file.write_text("hello", encoding="utf-8")
        plain_dir = self.root / "not_a_repo"
        plain_dir.mkdir()

        for bad_path in (None, "", "   ", self.root / "missing", regular_file, plain_dir):
            with self.subTest(bad_path=bad_path):
                report = analyze_git_evolution(bad_path)  # type: ignore[arg-type]
                self.assertEqual(report.status, "invalid_repository")
                self.assertIsNotNone(report.error)
                self.assertEqual(report.total_commits, 0)

    def test_subdirectory_inside_git_repo_is_not_treated_as_repo_root(self) -> None:
        repo = self._init_repo()
        _commit_files(
            repo,
            {"src/app.py": "print('hi')\n"},
            "Initial commit",
            "Alice",
            "alice@example.com",
            datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc),
        )
        subdir = Path(repo.working_tree_dir) / "src"  # type: ignore[arg-type]

        report = analyze_git_evolution(subdir)

        self.assertEqual(report.status, "invalid_repository")
        self.assertIsNotNone(report.error)

    def test_empty_repo_and_missing_rev_return_no_history(self) -> None:
        empty_repo = self._init_repo("empty")
        empty_report = analyze_git_evolution(empty_repo.working_tree_dir)  # type: ignore[arg-type]

        self.assertEqual(empty_report.status, "no_history")
        self.assertIsNotNone(empty_report.error)
        assert empty_report.error is not None
        self.assertEqual(empty_report.error.type, "NoGitHistory")
        self.assertEqual(empty_report.commits, [])

        repo = self._init_repo("with_commit")
        _commit_files(
            repo,
            {"app.py": "x = 1\n"},
            "Initial commit",
            "Alice",
            "alice@example.com",
            datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc),
        )
        missing_ref_report = analyze_git_evolution(
            repo.working_tree_dir,  # type: ignore[arg-type]
            rev="does-not-exist",
        )
        self.assertEqual(missing_ref_report.status, "no_history")
        self.assertEqual(missing_ref_report.error.type, "NoGitHistory")  # type: ignore[union-attr]

    def test_full_evolution_metrics_contributors_and_timeline(self) -> None:
        repo = self._init_repo("evolution")
        day1_t1 = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        day1_t2 = datetime(2026, 1, 1, 14, 0, tzinfo=timezone.utc)
        day2_t1 = datetime(2026, 1, 2, 11, 0, tzinfo=timezone.utc)
        day3_t1 = datetime(2026, 1, 3, 16, 0, tzinfo=timezone.utc)

        _commit_files(
            repo,
            {"app.py": "line1\nline2\n", "utils.py": "def f():\n    return 1\n"},
            "Initial commit\n\nAdd app and utils.",
            "Alice",
            "alice@example.com",
            day1_t1,
        )
        _commit_files(
            repo,
            {"app.py": "line1\nline2_mod\nline3\n"},
            "Update app",
            "Bob",
            "bob@example.com",
            day1_t2,
        )
        _commit_files(
            repo,
            {"app.py": "line1\nline2_mod\nline3\nline4\n", "readme.md": "# Title\n"},
            "Add line4 and readme",
            "Alice",
            "ALICE@example.com",  # Same email, different case -> same contributor
            day2_t1,
        )
        _commit_files(
            repo,
            {"app.py": "line1\nline2_mod\nline4\n"},
            "Remove line3",
            "Alice",
            "alice@example.com",
            day3_t1,
        )

        report = analyze_git_evolution(
            repo.working_tree_dir,  # type: ignore[arg-type]
            top_n_files=2,
            hotspot_min_commits=3,
            hotspot_frequency_threshold=0.5,
        )

        self.assertEqual(report.status, "ok")
        self.assertIsNone(report.error)
        self.assertEqual(report.total_commits, 4)
        self.assertEqual(report.total_files_seen, 3)
        # c1: +4/-0, c2: +2/-1, c3: +2/-0, c4: +0/-1 -> total +8/-2, churn 10
        self.assertEqual(report.total_additions, 8)
        self.assertEqual(report.total_deletions, 2)
        self.assertEqual(report.total_churn, 10)

        # Chronological oldest-first order
        self.assertEqual(
            [c.summary for c in report.commits],
            ["Initial commit", "Update app", "Add line4 and readme", "Remove line3"],
        )
        self.assertIn("Add app and utils.", report.commits[0].message)

        # Most modified files limited to top_n_files=2
        self.assertEqual(len(report.most_modified_files), 2)
        self.assertEqual(report.most_modified_files[0].file_path, "app.py")
        self.assertEqual(report.most_modified_files[0].commit_count, 4)
        self.assertEqual(report.most_modified_files[0].change_frequency, 1.0)
        self.assertEqual(report.most_modified_files[0].additions, 5)
        self.assertEqual(report.most_modified_files[0].deletions, 2)
        self.assertEqual(report.most_modified_files[0].total_churn, 7)
        self.assertEqual(report.most_modified_files[0].net_lines, 3)
        self.assertEqual(report.most_modified_files[0].author_count, 2)
        self.assertTrue(report.most_modified_files[0].is_hotspot)

        # Only app.py is a hotspot
        self.assertEqual([h.file_path for h in report.hotspots], ["app.py"])

        # Contributors grouped case-insensitively by email
        self.assertEqual(len(report.contributors), 2)
        alice, bob = report.contributors
        self.assertEqual(alice.name, "Alice")
        self.assertEqual(alice.commit_count, 3)
        self.assertEqual(alice.commit_share, 0.75)
        self.assertEqual(alice.files_touched, 3)
        self.assertEqual(bob.name, "Bob")
        self.assertEqual(bob.commit_count, 1)
        self.assertEqual(bob.commit_share, 0.25)
        self.assertEqual(bob.files_touched, 1)

        # Chronological UTC daily timeline
        self.assertEqual(
            [entry.date for entry in report.timeline],
            ["2026-01-01", "2026-01-02", "2026-01-03"],
        )
        day1 = report.timeline[0]
        self.assertEqual(day1.commit_count, 2)
        self.assertEqual(day1.active_contributors, 2)
        self.assertEqual(day1.files_changed, 2)
        self.assertEqual(day1.additions, 6)
        self.assertEqual(day1.deletions, 1)

    def test_statistical_outlier_hotspot_detection(self) -> None:
        repo = self._init_repo("outlier")
        base_time = datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc)
        commit_idx = 0

        def next_ts() -> datetime:
            nonlocal commit_idx
            commit_idx += 1
            return base_time.replace(day=commit_idx)

        # 8 normal files changed once each, plus core.py changed 4 times (out of 12 -> freq 0.33 < 0.5)
        for i in range(8):
            _commit_files(repo, {f"mod_{i}.py": f"v = {i}\n"}, f"Add mod_{i}", "Dev", "dev@example.com", next_ts())
        for rev in range(4):
            _commit_files(repo, {"core.py": f"v = {rev}\n"}, f"Update core {rev}", "Dev", "dev@example.com", next_ts())

        report = analyze_git_evolution(
            repo.working_tree_dir,  # type: ignore[arg-type]
            hotspot_min_commits=3,
            hotspot_frequency_threshold=0.5,
            hotspot_std_multiplier=1.5,
        )

        self.assertEqual(report.status, "ok")
        self.assertIsNotNone(report.hotspot_statistical_threshold)
        self.assertEqual([h.file_path for h in report.hotspots], ["core.py"])
        self.assertLess(report.hotspots[0].change_frequency, 0.5)

    def test_max_commits_caps_history(self) -> None:
        repo = self._init_repo("capped")
        for day in range(1, 6):
            _commit_files(
                repo,
                {"app.py": f"version = {day}\n"},
                f"Commit {day}",
                "Alice",
                "alice@example.com",
                datetime(2026, 3, day, 10, 0, tzinfo=timezone.utc),
            )

        report = analyze_git_evolution(
            repo.working_tree_dir,  # type: ignore[arg-type]
            max_commits=2,
        )

        self.assertEqual(report.status, "ok")
        self.assertEqual(report.total_commits, 2)
        self.assertEqual([c.summary for c in report.commits], ["Commit 4", "Commit 5"])

    def test_binary_file_and_json_serialization(self) -> None:
        repo = self._init_repo("binary")
        _commit_files(
            repo,
            {"asset.bin": b"\x00\x01\x02\xff", "code.py": "print('ok')\n"},
            "Add binary and code",
            "Alice",
            "alice@example.com",
            datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc),
        )

        report = analyze_git_evolution(repo.working_tree_dir)  # type: ignore[arg-type]
        payload = report.to_dict()
        parsed = json.loads(json.dumps(payload))

        self.assertEqual(parsed["status"], "ok")
        self.assertEqual(parsed["total_files_seen"], 2)
        self.assertEqual(parsed["limitations"], list(KNOWN_LIMITATIONS))
        self.assertIsNone(parsed["error"])

        by_file = {item["file_path"]: item for item in parsed["file_metrics"]}
        self.assertEqual(by_file["asset.bin"]["commit_count"], 1)
        self.assertEqual(by_file["asset.bin"]["additions"], 0)
        self.assertEqual(by_file["asset.bin"]["deletions"], 0)
        self.assertEqual(by_file["code.py"]["additions"], 1)


if __name__ == "__main__":
    unittest.main()
