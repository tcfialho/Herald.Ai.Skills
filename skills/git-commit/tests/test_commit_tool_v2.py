"""Focused deterministic tests for commit_tool v2 invariants.

Run:
    python tests/test_commit_tool_v2.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "commit_tool.py"


def run(cmd, cwd: Path, check=True):
    p = subprocess.run(cmd, cwd=cwd, text=True, encoding="utf-8", errors="surrogateescape", capture_output=True)
    if check and p.returncode != 0:
        raise AssertionError(f"command failed {p.returncode}: {cmd}\nstdout={p.stdout}\nstderr={p.stderr}")
    return p


def git(repo: Path, *args: str, check=True):
    return run(["git", *args], repo, check=check)


def tool(repo: Path, *args: str, check=True):
    p = run([sys.executable, str(TOOL), *args], repo, check=False)
    payload = json.loads(p.stdout) if p.stdout.strip() else {}
    if check and p.returncode != 0:
        raise AssertionError(f"tool failed {p.returncode}: {args}\npayload={payload}\nstderr={p.stderr}")
    return p.returncode, payload


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="git-commit-v2-test-"))
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "Test User")
        git(self.repo, "config", "user.email", "test@example.com")
        (self.repo / "base.txt").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "chore: initial")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def prepare_message_approve(self, filename="base.txt", content="approved\n", message="fix: update base"):
        (self.repo / filename).write_text(content, encoding="utf-8")
        _, prep = tool(self.repo, "prepare")
        temp_dir = prep["temp_dir"]
        _, upd = tool(self.repo, "plan-update", "--temp-dir", temp_dir, "--message", f"1={message}")
        self.assertEqual(upd["session_state"], "prepared")
        _, approved = tool(self.repo, "approve", "--temp-dir", temp_dir)
        self.assertEqual(approved["session_state"], "approved")
        return temp_dir

    def test_approved_snapshot_is_immutable_against_worktree_edit(self):
        t = self.prepare_message_approve()
        (self.repo / "base.txt").write_text("later\n", encoding="utf-8")
        _, out = tool(self.repo, "execute", "--temp-dir", t, "--confirm")
        self.assertEqual(out["session_state"], "executed")
        committed = git(self.repo, "show", "HEAD:base.txt").stdout
        self.assertEqual(committed, "approved\n")
        self.assertEqual((self.repo / "base.txt").read_text(encoding="utf-8"), "later\n")
        self.assertIn("base.txt", git(self.repo, "status", "--porcelain").stdout)
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_index_change_is_stale(self):
        t = self.prepare_message_approve()
        (self.repo / "other.txt").write_text("new\n", encoding="utf-8")
        git(self.repo, "add", "other.txt")
        rc, out = tool(self.repo, "execute", "--temp-dir", t, "--confirm", check=False)
        self.assertEqual(rc, 21)
        self.assertEqual(out["code"], "STALE_INDEX")
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_head_change_is_stale(self):
        t = self.prepare_message_approve()
        # Keep index equal to prepared snapshot, but move HEAD externally.
        git(self.repo, "commit", "-qm", "chore: external commit")
        rc, out = tool(self.repo, "execute", "--temp-dir", t, "--confirm", check=False)
        self.assertEqual(rc, 21)
        self.assertEqual(out["code"], "STALE_HEAD")
        # cleanup now refuses because session repo still matches; HEAD mismatch is irrelevant to cleanup.
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_direct_plan_edit_is_rejected(self):
        (self.repo / "base.txt").write_text("changed\n", encoding="utf-8")
        _, prep = tool(self.repo, "prepare")
        t = prep["temp_dir"]
        plan_path = Path(t) / "commit-plan.json"
        plan = prep["plan"]
        plan["groups"][0]["message"] = "fix: manual edit"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        rc, out = tool(self.repo, "validate", "--temp-dir", t, check=False)
        self.assertEqual(rc, 21)
        self.assertEqual(out["code"], "STALE_PLAN")
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_cleanup_refuses_unmanaged_directory(self):
        unmanaged = Path(tempfile.gettempdir()) / "git-commit-unmanaged-test"
        shutil.rmtree(unmanaged, ignore_errors=True)
        unmanaged.mkdir()
        marker = unmanaged / "keep.txt"
        marker.write_text("safe", encoding="utf-8")
        try:
            rc, out = tool(self.repo, "cleanup", "--temp-dir", str(unmanaged), check=False)
            self.assertEqual(rc, 23)
            self.assertEqual(out["code"], "UNMANAGED_TEMP_DIR")
            self.assertTrue(marker.exists())
        finally:
            shutil.rmtree(unmanaged, ignore_errors=True)

    def test_nul_safe_tab_and_newline_filename(self):
        weird = "odd\tname\nfile.txt"
        (self.repo / weird).write_text("hello", encoding="utf-8")
        _, prep = tool(self.repo, "prepare")
        self.assertEqual(prep["staged_files"][0]["path"], weird)
        t = prep["temp_dir"]
        gid = prep["plan"]["groups"][0]["id"]
        tool(self.repo, "plan-update", "--temp-dir", t, "--message", f"{gid}=feat: add odd filename")
        tool(self.repo, "approve", "--temp-dir", t)
        tool(self.repo, "execute", "--temp-dir", t, "--confirm")
        names = git(self.repo, "ls-tree", "-r", "--name-only", "-z", "HEAD").stdout.split("\0")
        self.assertIn(weird, names)
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_only_stages_just_the_requested_paths(self):
        (self.repo / "base.txt").write_text("wanted\n", encoding="utf-8")
        (self.repo / "gone.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "gone.txt")
        git(self.repo, "commit", "-qm", "chore: add gone")
        (self.repo / "gone.txt").unlink()
        (self.repo / "stray.log").write_text("junk\n", encoding="utf-8")
        _, prep = tool(self.repo, "prepare", "--only", "base.txt", "--only", "gone.txt")
        self.assertEqual(sorted(e["path"] for e in prep["staged_files"]), ["base.txt", "gone.txt"])
        t = prep["temp_dir"]
        gid = prep["plan"]["groups"][0]["id"]
        files = [e["path"] for e in prep["staged_files"]]
        tool(self.repo, "plan-update", "--temp-dir", t, "--plan-json", json.dumps(
            {"version": 1, "groups": [{"id": gid, "message": "fix: update base", "files": files}]}))
        tool(self.repo, "approve", "--temp-dir", t)
        tool(self.repo, "execute", "--temp-dir", t, "--confirm")
        self.assertEqual(git(self.repo, "status", "--porcelain").stdout, "?? stray.log\n")
        tool(self.repo, "cleanup", "--temp-dir", t)

    def test_only_refuses_foreign_index_and_bad_path(self):
        (self.repo / "base.txt").write_text("wanted\n", encoding="utf-8")
        rc, out = tool(self.repo, "prepare", "--only", "missing.txt", check=False)
        self.assertEqual((rc, out["code"]), (20, "ONLY_PATH_INVALID"))
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").stdout, "")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "new.py").write_text("x\n", encoding="utf-8")
        (self.repo / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
        (self.repo / "ignored.log").write_text("x\n", encoding="utf-8")
        for bad in (["src"], ["."], [""], ["../x"], ["base.txt", "missing.txt"], ["base.txt", "ignored.log"]):
            rc, out = tool(self.repo, "prepare", *[a for p in bad for a in ("--only", p)], check=False)
            self.assertEqual((rc, out["code"]), (20, "ONLY_PATH_INVALID"), bad)
            self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").stdout, "", bad)
        (self.repo / "other.txt").write_text("already staged\n", encoding="utf-8")
        git(self.repo, "add", "other.txt")
        rc, out = tool(self.repo, "prepare", "--only", "base.txt", check=False)
        self.assertEqual((rc, out["code"]), (20, "ONLY_INDEX_NOT_CLEAN"))
        self.assertEqual(out["foreign_paths"], ["other.txt"])
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").stdout, "other.txt\n")

    def test_state_transitions_through_push(self):
        remote = self.root / "origin.git"
        run(["git", "init", "--bare", "-q", str(remote)], self.root)
        git(self.repo, "remote", "add", "origin", str(remote))
        t = self.prepare_message_approve()
        _, exe = tool(self.repo, "execute", "--temp-dir", t, "--confirm")
        self.assertEqual(exe["session_state"], "executed")
        _, pushed = tool(
            self.repo, "push", "--remote", "origin", "--branch", "main",
            "--set-upstream", "--temp-dir", t,
        )
        self.assertEqual(pushed["session_state"], "pushed")
        state = json.loads((Path(t) / "session-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["state"], "pushed")
        tool(self.repo, "cleanup", "--temp-dir", t)


    def test_compact_results_and_verbose_escape_hatch(self):
        (self.repo / "base.txt").write_text("compact\n", encoding="utf-8")
        _, prep = tool(self.repo, "prepare")
        t = prep["temp_dir"]
        self.assertIn("plan", prep)
        self.assertIn("staged_files", prep)
        self.assertNotIn("plan_path", prep)
        self.assertNotIn("manifest_path", prep)
        self.assertNotIn("snapshot_index_path", prep)
        self.assertNotIn("plan_sha256", prep)

        _, val = tool(self.repo, "validate", "--temp-dir", t)
        self.assertEqual(set(val), {"status", "groups", "files", "session_state"})
        self.assertNotIn("plan", val)

        tool(self.repo, "cleanup", "--temp-dir", t)
        _, verbose = tool(self.repo, "prepare", "--verbose-result")
        vt = verbose["temp_dir"]
        for key in ("plan_path", "manifest_path", "session_path", "snapshot_index_path", "plan_sha256", "preflight", "validate"):
            self.assertIn(key, verbose)
        tool(self.repo, "cleanup", "--temp-dir", vt)

    def test_collect_can_create_plan_only_via_plan_update(self):
        (self.repo / "base.txt").write_text("changed\n", encoding="utf-8")
        _, col = tool(self.repo, "collect", "--max-files", "0")
        t = col["temp_dir"]
        plan = {"version": 1, "groups": [{"id": 1, "message": "fix: update base", "files": ["base.txt"]}]}
        _, upd = tool(self.repo, "plan-update", "--temp-dir", t, "--plan-json", json.dumps(plan))
        self.assertEqual(upd["plan"], plan)
        self.assertTrue((Path(t) / "commit-plan.json").exists())
        tool(self.repo, "cleanup", "--temp-dir", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
