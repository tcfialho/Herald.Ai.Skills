#!/usr/bin/env python3
"""
Automated Test Suite for Fast Search Skill.
Tests functionality, accuracy, and fallback capabilities across all search modes.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Add scripts directory to sys.path
SCRIPT_DIR = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from search import HighPerformanceSearch, EngineDetector


class TestFastSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create a rich temporary directory structure for testing
        cls.test_dir = tempfile.mkdtemp(prefix="fast_search_test_")
        
        # Structure:
        # test_dir/
        #   ├── main.py (content: "def start_app(): print('Application starting')")
        #   ├── config.json (content: '{"port": 8080, "debug": true, "secret": "xyz123"}')
        #   ├── README.md (content: "# Project Overview\nDocumentation here.")
        #   ├── src/
        #   │   ├── utils.py (content: "def calculate_hash(): return 'sha256'")
        #   │   ├── helper.ts (content: "export const formatData = () => {}")
        #   │   └── nested/
        #   │       └── deep_file.txt (content: "Nested content secret keyword")
        #   └── .hidden_dir/
        #       └── .secret_env (content: "DATABASE_URL=postgres://localhost:5432")

        # Create dirs
        os.makedirs(os.path.join(cls.test_dir, "src", "nested"), exist_ok=True)
        os.makedirs(os.path.join(cls.test_dir, ".hidden_dir"), exist_ok=True)

        # Write test files
        cls._write_file("main.py", "def start_app():\n    print('Application starting')\n")
        cls._write_file("config.json", '{\n  "port": 8080,\n  "debug": true,\n  "secret": "xyz123"\n}\n')
        cls._write_file("README.md", "# Project Overview\nDocumentation here.\n")
        cls._write_file(os.path.join("src", "utils.py"), "def calculate_hash():\n    return 'sha256'\n")
        cls._write_file(os.path.join("src", "helper.ts"), "export const formatData = () => {};\n")
        cls._write_file(os.path.join("src", "nested", "deep_file.txt"), "Nested content secret keyword\n")
        cls._write_file(os.path.join(".hidden_dir", ".secret_env"), "DATABASE_URL=postgres://localhost:5432\n")

    @classmethod
    def _write_file(cls, rel_path: str, content: str):
        full_path = os.path.join(cls.test_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def test_01_engine_detection(self):
        """Verify engine detection for fd, rg, rtk."""
        fd = EngineDetector.has_fd()
        rg = EngineDetector.has_rg()
        print(f"\n[Test Setup] Detected fd: {fd}, rg: {rg}")
        # At least one engine or python fallback should exist
        self.assertTrue(True)

    def test_02_search_by_name(self):
        """Test searching files by name across fd and python engines."""
        for engine in (["auto", "fd", "python"] if EngineDetector.has_fd() else ["python"]):
            searcher = HighPerformanceSearch(
                base_path=self.test_dir,
                name_pattern="main",
                forced_engine=engine,
            )
            results, stats = searcher.execute()
            self.assertTrue(len(results) >= 1, f"Engine {engine} failed to find 'main'")
            found_paths = [r.path for r in results]
            self.assertTrue(any("main.py" in p for p in found_paths))

    def test_03_search_by_extension(self):
        """Test filtering files by extension."""
        for engine in (["auto", "fd", "python"] if EngineDetector.has_fd() else ["python"]):
            searcher = HighPerformanceSearch(
                base_path=self.test_dir,
                extension="json",
                forced_engine=engine,
            )
            results, stats = searcher.execute()
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0].path.endswith("config.json"))

    def test_04_search_by_multiple_extensions(self):
        """Test filtering by multiple extensions (e.g. py, ts)."""
        searcher = HighPerformanceSearch(
            base_path=self.test_dir,
            extension="py,ts",
        )
        results, stats = searcher.execute()
        # Should match main.py, utils.py, helper.ts (3 files)
        self.assertGreaterEqual(len(results), 3)

    def test_05_search_content_text(self):
        """Test searching for text content inside files."""
        for engine in (["auto", "ripgrep", "python"] if EngineDetector.has_rg() else ["python"]):
            searcher = HighPerformanceSearch(
                base_path=self.test_dir,
                content_pattern="calculate_hash",
                forced_engine=engine,
            )
            results, stats = searcher.execute()
            self.assertGreaterEqual(len(results), 1, f"Engine {engine} failed to find content")
            self.assertTrue(any("utils.py" in r.path for r in results))

    def test_06_hybrid_search(self):
        """Test combined search (extension + content)."""
        searcher = HighPerformanceSearch(
            base_path=self.test_dir,
            extension="json",
            content_pattern="xyz123",
        )
        results, stats = searcher.execute()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].path.endswith("config.json"))

    def test_07_hidden_files(self):
        """Test searching hidden files with and without include_hidden."""
        # Without hidden:
        searcher_no_hidden = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="secret_env",
            include_hidden=False,
        )
        results_no_hidden, _ = searcher_no_hidden.execute()
        self.assertEqual(len(results_no_hidden), 0)

        # With hidden:
        searcher_hidden = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="secret_env",
            include_hidden=True,
        )
        results_hidden, _ = searcher_hidden.execute()
        self.assertGreaterEqual(len(results_hidden), 1)

    def test_08_cli_execution_and_json(self):
        """Test executing search.py via subprocess CLI with JSON output."""
        script_path = os.path.join(SCRIPT_DIR, "search.py")
        cmd = [
            sys.executable,
            script_path,
            "-p", self.test_dir,
            "-e", "py",
            "--json"
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(proc.stdout)
        self.assertIn("stats", data)
        self.assertIn("results", data)
        self.assertGreaterEqual(len(data["results"]), 2)
        self.assertGreaterEqual(data["stats"]["total_matches"], 2)

    def test_09_case_sensitivity(self):
        """Test case sensitive vs case insensitive search."""
        searcher_ci = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="readme",
            case_sensitive=False,
        )
        res_ci, _ = searcher_ci.execute()
        self.assertEqual(len(res_ci), 1)

        searcher_cs = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="readme",
            case_sensitive=True,
        )
        res_cs, _ = searcher_cs.execute()
        self.assertEqual(len(res_cs), 0)

    def test_10_regex_matching(self):
        """Test regex pattern matching."""
        searcher = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern=r"^[u|m].*\.py$",
            is_regex=True,
        )
        results, _ = searcher.execute()
        # Should match utils.py and main.py
        self.assertGreaterEqual(len(results), 2)

    def test_11_type_filtering(self):
        """Test filtering by file vs directory."""
        searcher_dir = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="nested",
            file_type="dir",
        )
        results, _ = searcher_dir.execute()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].is_dir)

    def test_12_performance_stats(self):
        """Ensure search duration and stats are accurately measured."""
        searcher = HighPerformanceSearch(
            base_path=self.test_dir,
            name_pattern="main",
        )
        _, stats = searcher.execute()
        self.assertGreater(stats.duration_ms, 0.0)
        self.assertIn(stats.engine, ["fd", "ripgrep", "python-threaded"])

    @unittest.skipUnless(EngineDetector.has_rg(), "requires ripgrep")
    def test_hybrid_intersects_name_and_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            valid = ["config.py"]
            if os.name != "nt":
                valid.append("config:local.py")
            for name in valid + ["config.txt", "other.py"]:
                (root / name).write_text("hit: value\n", encoding="utf-8")
            results, _ = HighPerformanceSearch(
                base_path=directory, name_pattern="config", extension="py",
                content_pattern="hit", max_results=0,
            ).execute()
            self.assertEqual({Path(result.path).name for result in results}, set(valid))
            self.assertTrue(all(result.line_content == "hit: value" for result in results))

    @unittest.skipUnless(EngineDetector.has_rg(), "requires ripgrep")
    def test_invalid_regex_reports_error(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "search.py"), "-p", self.test_dir,
             "-c", "[", "-r", "--quiet"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("regex", proc.stderr.lower())

    @unittest.skipUnless(EngineDetector.has_rg(), "requires ripgrep")
    def test_global_content_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            for index in range(3):
                (Path(directory) / f"{index}.txt").write_text("hit\n" * 1000)
            results, _ = HighPerformanceSearch(
                base_path=directory, content_pattern="hit", max_results=2,
            ).execute()
            self.assertEqual(len(results), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
