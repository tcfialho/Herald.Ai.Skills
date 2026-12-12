"""Regressions for multi-root searches and the metadata-first CLI."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/search.py"


class Compact(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.child = self.root / "nested"
        self.child.mkdir()
        self.file = self.child / "a.txt"
        self.file.write_text("match private details\n" * 8)

    def query(self, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *args],
                              text=True, capture_output=True, timeout=10)

    def test_overlap(self):
        r = self.query("-p",self.child,"-p",self.root,"-p",self.child,
                       "-c","match","--engine","python","--json","-m","0")
        data = json.loads(r.stdout)
        self.assertEqual(data["stats"]["scanned_path"], str(self.root))
        self.assertEqual([x["line_number"] for x in data["results"]],list(range(1,9)))

    def test_metadata(self):
        r = self.query("-p",self.root,"-c","match","--metadata")
        self.assertEqual(r.stdout.strip(), f"{self.file}:1 (8 matches)")
        self.assertFalse(r.stderr)

    def test_hidden_and_global_limit(self):
        hidden = self.root / ".hidden"
        hidden.mkdir()
        (hidden / "b.txt").write_text("match")
        r = self.query("-p",self.root,"-p",hidden,"-e","txt","--metadata")
        self.assertEqual(len(r.stdout.splitlines()),2)
        r = self.query("-p",self.child,"-p",hidden,"-e","txt","-m","1","--metadata")
        self.assertEqual(len(r.stdout.splitlines()),1)
        self.assertIn("Limit", r.stderr)

    def test_config_scope(self):
        self.assertEqual(self.query("--config","../outside").returncode,2)

    def test_invalid_root(self):
        self.assertEqual(self.query("-p",self.root,"-p",self.root/"missing","-n","a").returncode,2)

    def test_one_file(self):
        for engine in ("auto","python"):
            r = self.query("-p",self.file,"-c","match","--metadata","--engine",engine)
            self.assertEqual(r.stdout.strip(),f"{self.file}:1 (8 matches)",r.stderr)
