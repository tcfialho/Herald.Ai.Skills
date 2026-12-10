"""Deterministic tests with fake reviewers. Run: python tests/test_debate.py"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "debate.py"
LONG = "fato: x. " * 60


class DebateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "dossie"
        (self.root / "raw").mkdir(parents=True)
        (self.root / "raw" / "log.txt").write_text("cru")
        self.codex = Path(self.tmp.name) / "codex"
        self.agy = Path(self.tmp.name) / "delegate.py"
        self.fake(LONG + "\nVEREDITO: CONCORDO", LONG + "\n**VEREDITO: DISCORDO**")

    def tearDown(self):
        self.tmp.cleanup()

    def fake(self, codex, agy, codex_rc=0, extra=""):
        body = "#!/usr/bin/env python3\nimport sys,pathlib\n"
        self.codex.write_text(f"{body}p=sys.stdin.read()\npathlib.Path({str(self.tmp.name)!r},'seen').write_text(p)\n{extra}\nprint({codex!r})\nsys.exit({codex_rc})\n")
        self.codex.chmod(0o755)
        self.agy.write_text(f"{body}pathlib.Path({str(self.tmp.name)!r},'argv').write_text(repr(sys.argv))\nprint({agy!r})\n")

    def prompt(self, number, text="pergunta"):
        folder = self.root / f"rodada{number}"
        folder.mkdir(exist_ok=True)
        (folder / "prompt.md").write_text(text)
        return folder

    def run_round(self, number, *args):
        env = {**os.environ, "DEBATE_CODEX_BIN": str(self.codex), "DEBATE_AGY_DELEGATE": str(self.agy)}
        p = subprocess.run([sys.executable, str(TOOL), "--dir", str(self.root), "--round", str(number), *args],
                           text=True, capture_output=True, env=env)
        return p.returncode, json.loads(p.stdout)

    def test_first_round_saves_both_without_verdict(self):
        self.prompt(1)
        rc, out = self.run_round(1)
        self.assertEqual(rc, 0)
        self.assertNotIn("verdict", out["reviewers"]["codex"])
        self.assertNotIn("VEREDITO", Path(self.tmp.name, "seen").read_text())
        self.assertNotIn("changed_by_reviewers", out)

    def test_verdicts_are_parsed_in_round_two(self):
        self.prompt(1), self.run_round(1), self.prompt(2)
        rc, out = self.run_round(2)
        self.assertEqual((rc, out["reviewers"]["codex"]["verdict"], out["reviewers"]["agy"]["verdict"]), (0, "CONCORDO", "DISCORDO"))

    def test_round_two_needs_round_one(self):
        self.prompt(2)
        self.assertEqual(self.run_round(2)[0], 2)

    def test_round_three_needs_fresh_data(self):
        self.prompt(1), self.run_round(1), self.prompt(2)
        stale = self.prompt(3) / "novos_dados.md"
        self.assertEqual(self.run_round(3)[0], 2)
        stale.write_text("resultado medido " * 10)
        time.sleep(0.05)
        self.run_round(2)
        self.assertEqual(self.run_round(2)[0], 2, "must not overwrite silently")
        rc, out = self.run_round(3)
        self.assertEqual(rc, 2)
        self.assertIn("nao e dado novo", out["reason"])
        time.sleep(0.05)
        stale.write_text("resultado medido de novo " * 10)
        self.assertEqual(self.run_round(3)[0], 0)
        self.assertIn("resultado medido de novo", Path(self.tmp.name, "seen").read_text())
        self.prompt(4)
        time.sleep(0.05)
        (self.root / "rodada4" / "novos_dados.md").write_text(stale.read_text())
        self.assertEqual(self.run_round(4)[0], 2, "same text is not new data")

    def test_missing_or_ambiguous_verdict_is_not_a_vote(self):
        self.prompt(1), self.run_round(1), self.prompt(2)
        self.fake(LONG + "\nVEREDITO: CONCORDO | CONCORDO COM RESSALVA | DISCORDO", LONG + "\nVEREDITO: CONCORDO COM RESSALVA.")
        rc, out = self.run_round(2)
        self.assertEqual((rc, out["status"]), (1, "incomplete"))
        self.assertIsNone(out["reviewers"]["codex"]["verdict"])
        self.assertEqual(out["reviewers"]["agy"]["verdict"], "CONCORDO COM RESSALVA")
        self.fake(LONG + "\nVEREDITO: CONCORDO\nVEREDITO: DISCORDO", LONG)
        self.assertIsNone(self.run_round(2, "--overwrite")[1]["reviewers"]["codex"]["verdict"])
        self.fake(LONG + "\nVEREDITO: DISCORDO", LONG)
        rc, out = self.run_round(2, "--only", "codex", "--overwrite")
        self.assertEqual((rc, list(out["reviewers"])), (0, ["codex"]))

    def test_extra_dir_reaches_agy_and_is_watched(self):
        self.prompt(1, "x" * 200_000)
        extra = Path(self.tmp.name) / "codigo"
        extra.mkdir()
        self.assertEqual(self.run_round(1, "--extra-dir", str(extra / "nada"))[0], 2)
        self.fake(LONG, LONG, extra=f"pathlib.Path({str(extra)!r},'novo').write_text('x')")
        rc, out = self.run_round(1, "--extra-dir", str(extra))
        self.assertEqual((rc, out["status"]), (1, "files_changed"))
        self.assertIn(str(extra), Path(self.tmp.name, "argv").read_text())

    def test_failed_or_empty_reviewer_is_absent(self):
        self.prompt(1)
        self.fake(LONG, "ok", codex_rc=3)
        rc, out = self.run_round(1)
        self.assertEqual((rc, out["status"]), (1, "incomplete"))
        self.assertFalse(out["reviewers"]["codex"]["present"] or out["reviewers"]["agy"]["present"])
        self.assertFalse((self.root / "rodada1" / "codex.md").exists())

    def test_reviewer_that_edits_the_dossier_is_reported(self):
        self.prompt(1)
        self.fake(LONG, LONG, extra=f"pathlib.Path({str(self.root)!r},'raw','log.txt').write_text('mexido')")
        self.assertEqual(self.run_round(1)[1]["changed_by_reviewers"], [str(self.root / "raw" / "log.txt")])


if __name__ == "__main__":
    unittest.main()
