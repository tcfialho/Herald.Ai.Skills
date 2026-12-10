#!/usr/bin/env python3
"""Deterministic git commit orchestrator used by the git-commit skill.

The default flow is:
    prepare -> plan-update (optional/repeatable) -> validate -> approve -> execute
    -> push (optional) -> cleanup

Key guarantees:
- `prepare` still stages all changes with `git add -A` by default.
- Approval binds to an immutable snapshot of HEAD + the Git index + plan hash.
- `execute` commits from the frozen index, never from later working-tree content.
- Temp cleanup only removes session directories created by this tool.
- Session state transitions are explicit and validated.
- JSON files are written atomically.
- Git filename parsing uses NUL-delimited output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

# ---------------------------------------------------------------------------
# Constants / stable codes
# ---------------------------------------------------------------------------

TEMP_DIR_PREFIX = "git-commit-"
PLAN_FILENAME = "commit-plan.json"
MANIFEST_FILENAME = "staging-manifest.json"
SESSION_FILENAME = "session-state.json"
SNAPSHOT_INDEX_FILENAME = "snapshot.index"
DIFFS_SUBDIR = "diffs"
SESSION_MAGIC = "git-commit-session"
SESSION_VERSION = 2
MANIFEST_VERSION = 2

STATE_PREPARED = "prepared"
STATE_APPROVED = "approved"
STATE_EXECUTED = "executed"
STATE_PUSHED = "pushed"
STATE_FAILED = "failed"
VALID_STATES = {
    STATE_PREPARED,
    STATE_APPROVED,
    STATE_EXECUTED,
    STATE_PUSHED,
    STATE_FAILED,
}

ALLOWED_TYPES_DEFAULT: tuple[str, ...] = (
    "feat", "fix", "docs", "style", "refactor", "perf",
    "test", "build", "ci", "chore", "revert",
)
MAX_MESSAGE_LENGTH_DEFAULT = 72
MAX_FILES_DEFAULT = 50
MAX_DIFF_LINES_PER_FILE_DEFAULT = 80
SUMMARY_ONLY_THRESHOLD = 100

EXIT_OK = 0
EXIT_NOT_A_REPO = 10
EXIT_OP_IN_PROGRESS = 11
EXIT_WORKING_TREE_CLEAN = 12
EXIT_PLAN_INVALID = 20
EXIT_STALE = 21
EXIT_INVALID_STATE = 22
EXIT_UNMANAGED_TEMP = 23
EXIT_SNAPSHOT_ERROR = 24
EXIT_COMMIT_FAILED = 30
EXIT_ROLLBACK_FAILED = 31
EXIT_HOOK_BLOCKED = 40
EXIT_PUSH_FAILED = 50
EXIT_BRANCH_INVALID = 60
EXIT_BRANCH_EXISTS = 61
EXIT_CHECKOUT_FAILED = 62

CODE_UNMANAGED_TEMP_DIR = "UNMANAGED_TEMP_DIR"
CODE_SESSION_MISSING = "SESSION_MISSING"
CODE_SESSION_INVALID = "SESSION_INVALID"
CODE_INVALID_STATE = "INVALID_STATE"
CODE_STALE_HEAD = "STALE_HEAD"
CODE_STALE_INDEX = "STALE_INDEX"
CODE_STALE_PLAN = "STALE_PLAN"
CODE_SNAPSHOT_MISSING = "SNAPSHOT_MISSING"
CODE_SNAPSHOT_INVALID = "SNAPSHOT_INVALID"
CODE_COMMIT_CONTENT_MISMATCH = "COMMIT_CONTENT_MISMATCH"
CODE_PLAN_INVALID = "INVALID_PLAN"

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

VERBOSE_EVENTS = os.environ.get("COMMIT_TOOL_VERBOSE", "").lower() not in ("", "0", "false")


def emit_result(payload: dict[str, Any]) -> None:
    # ensure_ascii=True safely serializes unusual filenames represented with
    # Python surrogate escapes while remaining valid JSON.
    json.dump(payload, sys.stdout, ensure_ascii=True, separators=(",", ":"))
    sys.stdout.write("\n")
    sys.stdout.flush()


def emit_for_args(
    args: argparse.Namespace,
    compact: dict[str, Any],
    verbose: Optional[dict[str, Any]] = None,
) -> None:
    """Emit token-efficient output unless --verbose-result was requested."""
    emit_result(verbose if getattr(args, "verbose_result", False) and verbose is not None else compact)


def emit_event(level: str, event: str, **fields: Any) -> None:
    if level in ("debug", "info") and not VERBOSE_EVENTS:
        return
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": level,
        "event": event,
    }
    record.update(fields)
    sys.stderr.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def _error(code: str, message: str, **fields: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"status": "error", "code": code, "message": message}
    payload.update(fields)
    return payload


# ---------------------------------------------------------------------------
# Generic filesystem helpers
# ---------------------------------------------------------------------------


def _as_posix(path: Path) -> str:
    return str(path).replace("\\", "/")


def _plan_path(temp_dir: Path) -> Path:
    return temp_dir / PLAN_FILENAME


def _manifest_path(temp_dir: Path) -> Path:
    return temp_dir / MANIFEST_FILENAME


def _session_path(temp_dir: Path) -> Path:
    return temp_dir / SESSION_FILENAME


def _snapshot_index_path(temp_dir: Path) -> Path:
    return temp_dir / SNAPSHOT_INDEX_FILENAME


def _diffs_dir(temp_dir: Path) -> Path:
    return temp_dir / DIFFS_SUBDIR


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_write_text(path: Path, text: str) -> None:
    _atomic_write_bytes(path, text.encode("utf-8"))


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=True, indent=2) + "\n")


def _atomic_copy(src: Path, dst: Path) -> None:
    _atomic_write_bytes(dst, src.read_bytes())


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _short_hash(path: str) -> str:
    return hashlib.sha1(path.encode("utf-8", "surrogateescape")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Git wrapper / repository identity
# ---------------------------------------------------------------------------


def run_git(
    args: Sequence[str],
    *,
    input_text: Optional[str] = None,
    env: Optional[dict[str, str]] = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    full_env = os.environ.copy()
    full_env.setdefault("LC_ALL", "C")
    if env:
        full_env.update(env)
    emit_event("debug", "git.run", argv=["git", *args])
    result = subprocess.run(
        ["git", *args],
        input=input_text,
        env=full_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        check=False,
    )
    if check and result.returncode != 0:
        emit_event(
            "error", "git.failed", argv=["git", *args],
            exit_code=result.returncode, stderr=(result.stderr or "").strip(),
        )
        raise subprocess.CalledProcessError(
            result.returncode, ["git", *args], output=result.stdout, stderr=result.stderr,
        )
    return result


def _repo_identity() -> tuple[Optional[dict[str, str]], Optional[dict[str, Any]]]:
    top = run_git(["rev-parse", "--show-toplevel"], check=False)
    if top.returncode != 0:
        return None, _error("NOT_A_REPO", "Current directory is not a git working repository.")
    git_dir_res = run_git(["rev-parse", "--absolute-git-dir"], check=False)
    common_res = run_git(["rev-parse", "--git-common-dir"], check=False)
    if git_dir_res.returncode != 0 or common_res.returncode != 0:
        return None, _error("REPO_IDENTITY_FAILED", "Could not resolve repository identity.")
    root = Path(top.stdout.strip()).resolve()
    git_dir = Path(git_dir_res.stdout.strip()).resolve()
    common_raw = Path(common_res.stdout.strip())
    common = (root / common_raw).resolve() if not common_raw.is_absolute() else common_raw.resolve()
    return {
        "repo_root": _as_posix(root),
        "git_dir": _as_posix(git_dir),
        "git_common_dir": _as_posix(common),
    }, None


def _current_head() -> tuple[Optional[str], bool]:
    res = run_git(["rev-parse", "HEAD"], check=False)
    return (res.stdout.strip(), False) if res.returncode == 0 else (None, True)


def _current_branch() -> Optional[str]:
    res = run_git(["rev-parse", "--abbrev-ref", "HEAD"], check=False)
    if res.returncode != 0:
        return None
    value = res.stdout.strip()
    return value if value and value != "HEAD" else None


def _get_author() -> Optional[dict[str, Optional[str]]]:
    name = run_git(["config", "user.name"], check=False).stdout.strip() or None
    email = run_git(["config", "user.email"], check=False).stdout.strip() or None
    if name is None and email is None:
        return None
    return {"name": name, "email": email}


def _get_remote_info(branch: Optional[str], is_empty: bool) -> dict[str, Any]:
    remotes_raw = run_git(["remote"], check=False).stdout
    remote_names = [r for r in remotes_raw.splitlines() if r.strip()]
    if not remote_names:
        return {"has_remote": False, "remotes": []}
    info: dict[str, Any] = {
        "has_remote": True,
        "remotes": [{"name": name} for name in remote_names],
        "has_upstream": False,
    }
    if branch is None or is_empty:
        return info
    upstream_res = run_git(["rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}"], check=False)
    if upstream_res.returncode != 0:
        return info
    upstream = upstream_res.stdout.strip()
    if not upstream:
        return info
    info["has_upstream"] = True
    info["upstream"] = upstream
    info["upstream_remote"] = upstream.split("/", 1)[0] if "/" in upstream else None
    ab_res = run_git(["rev-list", "--left-right", "--count", f"{upstream}...HEAD"], check=False)
    if ab_res.returncode == 0:
        parts = ab_res.stdout.strip().split()
        if len(parts) == 2:
            try:
                info["behind"] = int(parts[0])
                info["ahead"] = int(parts[1])
            except ValueError:
                pass
    return info


def _index_path() -> Optional[Path]:
    res = run_git(["rev-parse", "--git-path", "index"], check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return None
    p = Path(res.stdout.strip())
    return p.resolve() if p.is_absolute() else (Path.cwd() / p).resolve()


def _index_tree_oid(env: Optional[dict[str, str]] = None) -> tuple[Optional[str], Optional[str]]:
    res = run_git(["write-tree"], env=env, check=False)
    if res.returncode != 0:
        return None, (res.stderr or "").strip()
    return res.stdout.strip(), None


# ---------------------------------------------------------------------------
# Managed session / safe cleanup
# ---------------------------------------------------------------------------


def _new_session(temp_dir: Path, repo: dict[str, str], head: Optional[str], index_tree: str) -> dict[str, Any]:
    session = {
        "magic": SESSION_MAGIC,
        "version": SESSION_VERSION,
        "session_id": str(uuid.uuid4()),
        "temp_dir": _as_posix(temp_dir.resolve()),
        "repo": repo,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "state": STATE_PREPARED,
        "head_oid": head,
        "index_tree_oid": index_tree,
        "plan_revision": 0,
        "plan_sha256": None,
        "approved_plan_sha256": None,
        "executed_commits": [],
        "head_after": None,
    }
    _atomic_write_json(_session_path(temp_dir), session)
    return session


def _save_session(temp_dir: Path, session: dict[str, Any]) -> None:
    session["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _atomic_write_json(_session_path(temp_dir), session)


def _is_temp_location(temp_dir: Path) -> bool:
    try:
        resolved = temp_dir.resolve()
        root = Path(tempfile.gettempdir()).resolve()
        return resolved.parent == root and resolved.name.startswith(TEMP_DIR_PREFIX)
    except OSError:
        return False


def _load_managed_session(
    temp_dir: Path,
    *,
    require_repo_match: bool = True,
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    if not temp_dir.exists() or not temp_dir.is_dir():
        return None, _error(CODE_SESSION_MISSING, "Session directory does not exist.", path=_as_posix(temp_dir))
    if not _is_temp_location(temp_dir):
        return None, _error(
            CODE_UNMANAGED_TEMP_DIR,
            "Refusing a temp directory outside the tool-managed OS temp location.",
            path=_as_posix(temp_dir),
        )
    state_path = _session_path(temp_dir)
    if not state_path.exists():
        return None, _error(
            CODE_UNMANAGED_TEMP_DIR,
            "Refusing a directory that does not contain a git-commit session marker.",
            path=_as_posix(temp_dir),
        )
    try:
        session = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, _error(CODE_SESSION_INVALID, "Session state is unreadable or invalid JSON.", detail=str(exc))
    if (
        not isinstance(session, dict)
        or session.get("magic") != SESSION_MAGIC
        or session.get("version") != SESSION_VERSION
        or session.get("state") not in VALID_STATES
        or session.get("temp_dir") != _as_posix(temp_dir.resolve())
    ):
        return None, _error(CODE_SESSION_INVALID, "Session marker/schema validation failed.")
    if require_repo_match:
        repo, repo_err = _repo_identity()
        if repo_err is not None or repo != session.get("repo"):
            return None, _error(
                CODE_UNMANAGED_TEMP_DIR,
                "Session belongs to a different repository.",
                session_repo=session.get("repo"), current_repo=repo,
            )
    return session, None


def _require_state(session: dict[str, Any], allowed: Sequence[str]) -> Optional[dict[str, Any]]:
    if session.get("state") not in allowed:
        return _error(
            CODE_INVALID_STATE,
            f"Session state `{session.get('state')}` does not allow this operation.",
            state=session.get("state"), allowed=list(allowed),
        )
    return None


def _cleanup_temp_dir(temp_dir: Path) -> tuple[bool, Optional[dict[str, Any]]]:
    if not temp_dir.exists():
        return True, None
    _, err = _load_managed_session(temp_dir, require_repo_match=True)
    if err is not None:
        return False, err
    try:
        shutil.rmtree(temp_dir)
    except OSError as exc:
        return False, _error("CLEANUP_FAILED", "Could not remove managed session directory.", detail=str(exc))
    return (not temp_dir.exists()), None


# ---------------------------------------------------------------------------
# NUL-safe staged/index parsing
# ---------------------------------------------------------------------------


def _parse_name_status_z(raw: str) -> list[dict[str, str]]:
    tokens = raw.split("\0")
    if tokens and tokens[-1] == "":
        tokens.pop()
    entries: list[dict[str, str]] = []
    seen: set[str] = set()
    i = 0
    while i < len(tokens):
        status_raw = tokens[i]
        i += 1
        if not status_raw:
            continue
        status = status_raw[0]
        if status in {"R", "C"}:
            if i + 1 >= len(tokens):
                break
            old_path, new_path = tokens[i], tokens[i + 1]
            i += 2
            if new_path in seen:
                continue
            seen.add(new_path)
            entries.append({"status": status, "path": new_path, "old_path": old_path})
        elif status in {"A", "M", "D", "T", "U"}:
            if i >= len(tokens):
                break
            path = tokens[i]
            i += 1
            if path in seen:
                continue
            seen.add(path)
            entries.append({"status": status, "path": path})
        else:
            # Unknown status: consume one path when present, return it so the
            # validator can reject/diagnose rather than silently drop it.
            if i < len(tokens):
                path = tokens[i]
                i += 1
                if path not in seen:
                    seen.add(path)
                    entries.append({"status": status, "path": path})
    return entries


def _staged_entries_from_git(env: Optional[dict[str, str]] = None) -> list[dict[str, str]]:
    res = run_git(["diff", "--cached", "--name-status", "-z", "--find-renames=50"], env=env)
    return _parse_name_status_z(res.stdout)


def _parse_numstat_totals_z(raw: str) -> tuple[int, int]:
    added = 0
    removed = 0
    for token in raw.split("\0"):
        if token.count("\t") < 2:
            continue
        a, r, _rest = token.split("\t", 2)
        if a == "-" or r == "-":
            continue
        try:
            added += int(a)
            removed += int(r)
        except ValueError:
            continue
    return added, removed


def _commit_paths_for_entry(entry: dict[str, Any]) -> list[str]:
    if isinstance(entry.get("commit_paths"), list):
        return [str(p) for p in entry["commit_paths"]]
    if entry.get("status") in {"R", "C"} and entry.get("old_path"):
        return [str(entry["old_path"]), str(entry["path"])]
    return [str(entry["path"])]


def _all_staged_paths(entries: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for entry in entries:
        out.update(_commit_paths_for_entry(entry))
    return out


def _canonical_staged_paths(entries: list[dict[str, Any]]) -> set[str]:
    return {str(e["path"]) for e in entries}


def _expand_commit_paths(files: Sequence[str], entries: list[dict[str, Any]]) -> list[str]:
    by_any: dict[str, dict[str, Any]] = {}
    for entry in entries:
        by_any[str(entry["path"])] = entry
        if entry.get("old_path"):
            by_any[str(entry["old_path"])] = entry
    ordered: list[str] = []
    seen: set[str] = set()
    for p in files:
        entry = by_any.get(p)
        for candidate in _commit_paths_for_entry(entry) if entry else [p]:
            if candidate not in seen:
                seen.add(candidate)
                ordered.append(candidate)
    return ordered


def _snapshot_index_records(snapshot_env: dict[str, str]) -> dict[str, tuple[str, str]]:
    res = run_git(["ls-files", "--stage", "-z"], env=snapshot_env, check=False)
    if res.returncode != 0 or not res.stdout:
        return {}
    records: dict[str, tuple[str, str]] = {}
    for entry in res.stdout.split("\0"):
        if not entry:
            continue
        meta, sep, actual_path = entry.partition("\t")
        if not sep:
            continue
        parts = meta.split(" ")
        if len(parts) == 3 and parts[2] == "0":
            records[actual_path] = (parts[0], parts[1])
    return records


def _snapshot_index_record(path: str, snapshot_env: dict[str, str]) -> Optional[tuple[str, str, str]]:
    res = run_git(["ls-files", "--stage", "-z", "--", path], env=snapshot_env, check=False)
    if res.returncode != 0 or not res.stdout:
        return None
    # Format: "<mode> <oid> <stage>\t<path>\0". A valid prepared index has stage 0.
    record = res.stdout.split("\0", 1)[0]
    meta, sep, actual_path = record.partition("\t")
    if not sep:
        return None
    parts = meta.split(" ")
    if len(parts) != 3 or parts[2] != "0" or actual_path != path:
        return None
    return parts[0], parts[1], actual_path


# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------


def _preflight_result() -> tuple[int, dict[str, Any]]:
    rev = run_git(["rev-parse", "--git-dir"], check=False)
    if rev.returncode != 0:
        return EXIT_NOT_A_REPO, _error("NOT_A_REPO", "Current directory is not a git repository.")

    git_dir = Path(rev.stdout.strip())
    markers = {
        "merge": git_dir / "MERGE_HEAD",
        "rebase": git_dir / "REBASE_HEAD",
        "cherry_pick": git_dir / "CHERRY_PICK_HEAD",
        "revert": git_dir / "REVERT_HEAD",
    }
    for op_name, marker_path in markers.items():
        if marker_path.exists():
            return EXIT_OP_IN_PROGRESS, _error(
                "OP_IN_PROGRESS", f"{op_name} in progress; finish or abort it first.", operation=op_name,
            )

    head, is_empty = _current_head()
    branch = _current_branch()
    author = _get_author()
    remote_info = _get_remote_info(branch, is_empty)
    status = run_git(["status", "--porcelain", "-z"])
    if not status.stdout:
        return EXIT_WORKING_TREE_CLEAN, {
            "status": "clean", "code": "WORKING_TREE_CLEAN",
            "message": "Working tree clean. Nothing to commit.",
            "branch": branch, "head": head, "is_empty": is_empty,
            "author": author, "remote_info": remote_info,
        }
    return EXIT_OK, {
        "status": "ok", "branch": branch, "head": head, "is_empty": is_empty,
        "author": author, "remote_info": remote_info,
    }


def cmd_preflight(args: argparse.Namespace) -> int:
    code, payload = _preflight_result()
    if code == EXIT_OK:
        compact = {k: payload[k] for k in ("status", "branch", "author", "remote_info") if k in payload}
        emit_for_args(args, compact, payload)
    else:
        emit_result(payload)
    return code


# ---------------------------------------------------------------------------
# Snapshot manifest / collect
# ---------------------------------------------------------------------------


def _write_staging_manifest(
    temp_dir: Path,
    entries: list[dict[str, Any]],
    *,
    head_oid: Optional[str],
    index_tree_oid: str,
) -> None:
    snapshot_env = {"GIT_INDEX_FILE": str(_snapshot_index_path(temp_dir))}
    records = _snapshot_index_records(snapshot_env)
    manifest_entries: list[dict[str, Any]] = []
    for entry in entries:
        item: dict[str, Any] = {
            "status": entry["status"],
            "path": entry["path"],
            "commit_paths": _commit_paths_for_entry(entry),
        }
        if entry.get("old_path"):
            item["old_path"] = entry["old_path"]
        rec = records.get(str(entry["path"]))
        if rec is not None:
            item["index"] = {"mode": rec[0], "oid": rec[1]}
        manifest_entries.append(item)
    payload = {
        "version": MANIFEST_VERSION,
        "head_oid": head_oid,
        "index_tree_oid": index_tree_oid,
        "snapshot_index": SNAPSHOT_INDEX_FILENAME,
        "entries": manifest_entries,
    }
    _atomic_write_json(_manifest_path(temp_dir), payload)


def _load_staging_manifest(temp_dir: Path) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    path = _manifest_path(temp_dir)
    if not path.exists():
        return None, _error("MANIFEST_MISSING", "staging-manifest.json is missing.", path=_as_posix(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, _error("MANIFEST_INVALID_JSON", "staging-manifest.json is invalid.", detail=str(exc))
    if not isinstance(data, dict) or data.get("version") != MANIFEST_VERSION or not isinstance(data.get("entries"), list):
        return None, _error("MANIFEST_SCHEMA", "Unsupported or invalid staging manifest schema.")
    return data, None


def _collect_diff(path: str, unified_lines: int) -> tuple[str, int]:
    res = run_git(["diff", "--cached", f"--unified={unified_lines}", "--", path], check=False)
    text = res.stdout or ""
    return text, len(text.splitlines())


def _stage_only(paths: list[str]) -> Optional[dict[str, Any]]:
    """Stage exactly the files in `paths`. Refuse directories and a dirty index."""
    malformed = [p for p in paths if not p.strip() or p.startswith("/") or os.path.normpath(p).replace(os.sep, "/") != p
                 or p == "." or p.split("/")[0] == ".."]
    if malformed:
        return _error("ONLY_PATH_INVALID", "--only takes plain repo-relative file paths.", invalid_paths=malformed)
    specs = [f":(top,literal){p}" for p in paths]
    touched = run_git(
        ["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", *specs], check=False)
    if touched.returncode != 0:
        return _error("ONLY_PATH_INVALID", "Invalid path for --only.", git_stderr=touched.stderr.strip())
    expanded = sorted({line[3:] for line in touched.stdout.split("\0") if line} - set(paths))
    if expanded:
        return _error(
            "ONLY_PATH_INVALID", "--only takes repo-relative files, not directories; name each file.",
            unnamed_paths=expanded,
        )
    before = run_git(["diff", "--cached", "--name-only", "--no-renames", "-z"]).stdout
    requested = run_git(["diff", "--cached", "--name-only", "--no-renames", "-z", "--", *specs]).stdout
    foreign = sorted({p for p in before.split("\0") if p} - {p for p in requested.split("\0") if p})
    if foreign:
        return _error(
            "ONLY_INDEX_NOT_CLEAN",
            "The index already holds changes outside the requested paths; nothing was staged.",
            foreign_paths=foreign,
        )
    # A real `git add` with one ignored path fails but still stages the others; the dry run does not.
    added = run_git(["add", "--dry-run", "-A", "--", *specs], check=False)
    if added.returncode == 0:
        added = run_git(["add", "-A", "--", *specs], check=False)
    if added.returncode != 0:
        return _error("ONLY_PATH_INVALID", "Could not stage the requested paths.", git_stderr=added.stderr.strip())
    return None


def _collect_core(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    only = getattr(args, "only", None)
    if only:
        only_err = _stage_only(only)
        if only_err is not None:
            return EXIT_PLAN_INVALID, only_err
        emit_event("info", "collect.staged_only", count=len(only))
    elif args.no_add:
        emit_event("info", "collect.skip_add", reason="--no-add")
    else:
        run_git(["add", "-A"])
        emit_event("info", "collect.staged_all")

    entries = _staged_entries_from_git()
    if not entries:
        return EXIT_WORKING_TREE_CLEAN, {
            "status": "clean", "code": "WORKING_TREE_CLEAN",
            "message": "Nothing is staged." if (args.no_add or only) else "Nothing is staged after `git add -A`.",
        }

    repo, repo_err = _repo_identity()
    if repo_err is not None or repo is None:
        return EXIT_NOT_A_REPO, repo_err or _error("NOT_A_REPO", "Repository identity unavailable.")

    head_oid, _is_empty = _current_head()
    index_tree_oid, tree_err = _index_tree_oid()
    if index_tree_oid is None:
        return EXIT_SNAPSHOT_ERROR, _error(CODE_SNAPSHOT_INVALID, "Could not freeze the current index tree.", git_stderr=tree_err)

    temp_dir = Path(tempfile.mkdtemp(prefix=TEMP_DIR_PREFIX)).resolve()
    try:
        _new_session(temp_dir, repo, head_oid, index_tree_oid)
        src_index = _index_path()
        if src_index is None or not src_index.exists():
            cleaned, _ = _cleanup_temp_dir(temp_dir)
            return EXIT_SNAPSHOT_ERROR, _error(CODE_SNAPSHOT_MISSING, "Git index file could not be located.", cleaned=cleaned)
        _atomic_copy(src_index, _snapshot_index_path(temp_dir))

        snapshot_env = {"GIT_INDEX_FILE": str(_snapshot_index_path(temp_dir))}
        frozen_tree, frozen_err = _index_tree_oid(snapshot_env)
        if frozen_tree != index_tree_oid:
            cleaned, _ = _cleanup_temp_dir(temp_dir)
            return EXIT_SNAPSHOT_ERROR, _error(
                CODE_SNAPSHOT_INVALID,
                "Frozen index does not match the index tree captured at prepare time.",
                expected=index_tree_oid, actual=frozen_tree, detail=frozen_err, cleaned=cleaned,
            )

        max_files = getattr(args, "max_files", MAX_FILES_DEFAULT)
        diffs_dir: Optional[Path] = None
        if max_files > 0:
            diffs_dir = _diffs_dir(temp_dir)
            diffs_dir.mkdir(parents=True, exist_ok=True)

        numstat = run_git(["diff", "--cached", "--numstat", "-z"])
        added_total, removed_total = _parse_numstat_totals_z(numstat.stdout)
        summary_only = len(entries) > SUMMARY_ONLY_THRESHOLD
        truncated = False
        diffs_emitted = 0

        payload_entries: list[dict[str, Any]] = []
        for raw_entry in entries:
            entry: dict[str, Any] = dict(raw_entry)
            commit_paths = _commit_paths_for_entry(entry)
            if len(commit_paths) > 1:
                entry["commit_paths"] = commit_paths
            if diffs_dir is not None and entry["status"] != "D" and not summary_only:
                if diffs_emitted >= max_files:
                    truncated = True
                else:
                    diff_text, line_count = _collect_diff(entry["path"], args.max_diff_lines_per_file)
                    diff_path = diffs_dir / f"{_short_hash(entry['path'])}.diff"
                    _atomic_write_text(diff_path, diff_text)
                    entry["diff_file"] = _as_posix(diff_path)
                    entry["diff_lines"] = line_count
                    diffs_emitted += 1
            payload_entries.append(entry)

        _write_staging_manifest(
            temp_dir, payload_entries, head_oid=head_oid, index_tree_oid=index_tree_oid,
        )
        return EXIT_OK, {
            "status": "ok",
            "temp_dir": _as_posix(temp_dir),
            "plan_path": _as_posix(_plan_path(temp_dir)),
            "manifest_path": _as_posix(_manifest_path(temp_dir)),
            "session_path": _as_posix(_session_path(temp_dir)),
            "snapshot_index_path": _as_posix(_snapshot_index_path(temp_dir)),
            "session_state": STATE_PREPARED,
            "staged_files": payload_entries,
            "total_staged": len(payload_entries),
            "diff_summary": {"total_added": added_total, "total_removed": removed_total},
            "summary_only": summary_only,
            "truncated": truncated or max_files <= 0,
            **({"diffs_dir": _as_posix(diffs_dir)} if diffs_dir is not None else {}),
        }
    except Exception:
        # The sentinel already exists, so this removal is guarded.
        _cleanup_temp_dir(temp_dir)
        raise


def _compact_collect_payload(payload: dict[str, Any], *, include_diff_meta: bool) -> dict[str, Any]:
    keys = ("status", "temp_dir", "session_state", "staged_files", "total_staged", "diff_summary")
    out = {k: payload[k] for k in keys if k in payload}
    if include_diff_meta:
        for key in ("summary_only", "truncated"):
            if key in payload:
                out[key] = payload[key]
    return out


def cmd_collect(args: argparse.Namespace) -> int:
    code, payload = _collect_core(args)
    if code == EXIT_OK:
        emit_for_args(args, _compact_collect_payload(payload, include_diff_meta=args.max_files > 0), payload)
    else:
        emit_result(payload)
    return code


# ---------------------------------------------------------------------------
# Auto-plan / plan IO
# ---------------------------------------------------------------------------


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/")


def _bucket_key(path: str) -> str:
    parts = _normalize_path(path).split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else parts[0]


def _fit_message(message: str, max_length: int) -> str:
    return message if len(message) <= max_length else message[:max_length].rstrip()


def _infer_commit_type(entries: list[dict[str, Any]], bucket: str) -> str:
    norm = [_normalize_path(str(e["path"])) for e in entries]
    lower_bucket = bucket.lower()
    if all(p.endswith((".md", ".rst")) for p in norm):
        return "docs"
    if "test" in lower_bucket or any("/test" in p or p.startswith("test") for p in norm):
        return "test"
    if all(p.endswith((".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".lock")) for p in norm):
        return "chore"
    if all(e["status"] == "A" for e in entries):
        return "feat"
    return "refactor"


def _build_group_message(commit_type: str, bucket: str, entries: list[dict[str, Any]], max_length: int) -> str:
    slug = _normalize_path(bucket)
    if slug.startswith("skills/"):
        slug = slug[len("skills/"):]
    slug = re.sub(r"\s+", " ", slug.replace("/", " ")).strip() or "staged files"
    verb = "add" if all(e["status"] == "A" for e in entries) else "update"
    prefix = f"{commit_type}: {verb} "
    budget = max_length - len(prefix)
    if budget < 1:
        return _fit_message(f"{commit_type}: {verb}", max_length)
    return _fit_message(prefix + slug[:budget].rstrip(), max_length)


def _draft_plan_from_entries(entries: list[dict[str, Any]], max_length: int = MAX_MESSAGE_LENGTH_DEFAULT) -> dict[str, Any]:
    deletions = sorted(str(e["path"]) for e in entries if e.get("status") == "D")
    others = [e for e in entries if e.get("status") != "D"]
    buckets: dict[str, list[dict[str, Any]]] = {}
    for entry in others:
        buckets.setdefault(_bucket_key(str(entry["path"])), []).append(entry)
    groups: list[dict[str, Any]] = []
    gid = 1
    if deletions:
        groups.append({"id": gid, "message": _fit_message("chore: remove deleted paths", max_length), "files": deletions})
        gid += 1
    for key in sorted(buckets):
        group_entries = sorted(buckets[key], key=lambda e: str(e["path"]))
        ctype = _infer_commit_type(group_entries, key)
        groups.append({
            "id": gid,
            "message": _build_group_message(ctype, key, group_entries, max_length),
            "files": [str(e["path"]) for e in group_entries],
        })
        gid += 1
    if not groups:
        groups.append({"id": 1, "message": "chore: update staged files", "files": sorted(_canonical_staged_paths(entries))})
    return {"version": 1, "groups": groups}


def _write_plan(plan_path: Path, plan: dict[str, Any]) -> str:
    _atomic_write_json(plan_path, plan)
    return _sha256_file(plan_path)


def _load_plan(plan_path: Path) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    if not plan_path.exists():
        return None, _error("PLAN_FILE_MISSING", "commit-plan.json is missing.", path=_as_posix(plan_path))
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, _error("PLAN_FILE_INVALID_JSON", "commit-plan.json is invalid JSON.", detail=str(exc))
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        return None, _error("PLAN_SCHEMA_ROOT", "Plan must be an object with a `groups` array.")
    return data, None


def build_commit_regex(allowed_types: Sequence[str], max_length: int) -> re.Pattern[str]:
    types_alt = "|".join(re.escape(t) for t in allowed_types)
    return re.compile(rf"^(?:{types_alt})!?: .{{1,{max_length}}}$")


def _validate_plan_core(
    plan: dict[str, Any],
    *,
    allowed_types: Sequence[str],
    max_length: int,
    staged_entries: list[dict[str, Any]],
) -> tuple[bool, list[dict[str, Any]], int]:
    regex = build_commit_regex(allowed_types, max_length)
    errors: list[dict[str, Any]] = []
    plan_paths: list[str] = []
    path_to_groups: dict[str, list[Any]] = {}
    groups = plan.get("groups", [])
    if not groups:
        errors.append({"code": "EMPTY_PLAN", "hint": "Plan must contain at least one group."})
    if len(groups) > max(1, len(staged_entries)):
        errors.append({"code": "TOO_MANY_GROUPS", "groups": len(groups), "staged_files": len(staged_entries)})
    for idx, group in enumerate(groups, start=1):
        if not isinstance(group, dict):
            errors.append({"code": "INVALID_GROUP", "index": idx})
            continue
        gid = group.get("id", idx)
        message = group.get("message", "")
        files = group.get("files", [])
        if not isinstance(message, str) or not regex.match(message):
            errors.append({
                "code": "INVALID_MESSAGE_FORMAT", "group_id": gid, "message": message,
                "hint": f"Expected `<type>[!]: <description>` up to {max_length} chars; scope is not allowed.",
            })
        if not isinstance(files, list) or not files:
            errors.append({"code": "EMPTY_FILE_LIST", "group_id": gid})
            continue
        for path in files:
            if not isinstance(path, str) or not path:
                errors.append({"code": "INVALID_FILE_ENTRY", "group_id": gid, "value": path})
                continue
            plan_paths.append(path)
            path_to_groups.setdefault(path, []).append(gid)
    for path, gids in path_to_groups.items():
        if len(gids) > 1:
            errors.append({"code": "DUPLICATE_FILE_ACROSS_GROUPS", "path": path, "groups": gids})

    staged_all = _all_staged_paths(staged_entries)
    canonical = _canonical_staged_paths(staged_entries)
    plan_set = set(plan_paths)
    for path in sorted(plan_set):
        if path not in staged_all:
            errors.append({"code": "FILE_NOT_STAGED", "path": path})
    missing = sorted(canonical - plan_set)
    if missing:
        errors.append({"code": "STAGED_BUT_UNASSIGNED", "paths": missing})
    return (not errors, errors, len(plan_paths))


def _manifest_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(x) for x in manifest.get("entries", []) if isinstance(x, dict)]


def _check_snapshot_freshness(
    temp_dir: Path,
    session: dict[str, Any],
    *,
    check_index: bool = True,
) -> Optional[dict[str, Any]]:
    current_head, _ = _current_head()
    if current_head != session.get("head_oid"):
        return _error(
            CODE_STALE_HEAD,
            "HEAD changed after prepare; the approved snapshot is stale.",
            prepared_head=session.get("head_oid"), current_head=current_head,
        )
    if check_index:
        current_tree, tree_err = _index_tree_oid()
        if current_tree is None:
            return _error(CODE_STALE_INDEX, "Current index cannot be compared to the prepared snapshot.", detail=tree_err)
        if current_tree != session.get("index_tree_oid"):
            return _error(
                CODE_STALE_INDEX,
                "The Git index changed after prepare; refresh the session before committing.",
                prepared_index_tree=session.get("index_tree_oid"), current_index_tree=current_tree,
            )
    snapshot = _snapshot_index_path(temp_dir)
    if not snapshot.exists():
        return _error(CODE_SNAPSHOT_MISSING, "Frozen index snapshot is missing.")
    snapshot_tree, snap_err = _index_tree_oid({"GIT_INDEX_FILE": str(snapshot)})
    if snapshot_tree != session.get("index_tree_oid"):
        return _error(
            CODE_SNAPSHOT_INVALID,
            "Frozen index snapshot no longer matches its recorded tree.",
            expected=session.get("index_tree_oid"), actual=snapshot_tree, detail=snap_err,
        )
    return None


def _load_validated_context(
    temp_dir: Path,
    *,
    allowed_types: Sequence[str],
    max_length: int,
    check_freshness: bool,
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]], Optional[dict[str, Any]], list[dict[str, Any]], Optional[dict[str, Any]]]:
    session, session_err = _load_managed_session(temp_dir)
    if session_err is not None or session is None:
        return None, None, None, [], session_err
    manifest, manifest_err = _load_staging_manifest(temp_dir)
    if manifest_err is not None or manifest is None:
        return session, None, None, [], manifest_err
    if check_freshness:
        stale = _check_snapshot_freshness(temp_dir, session)
        if stale is not None:
            return session, manifest, None, [], stale
    plan, plan_err = _load_plan(_plan_path(temp_dir))
    if plan_err is not None or plan is None:
        return session, manifest, None, [], plan_err
    entries = _manifest_entries(manifest)
    ok, errors, _ = _validate_plan_core(
        plan, allowed_types=allowed_types, max_length=max_length, staged_entries=entries,
    )
    if not ok:
        return session, manifest, plan, entries, {
            "status": "invalid", "code": CODE_PLAN_INVALID, "errors": errors,
        }
    return session, manifest, plan, entries, None


# ---------------------------------------------------------------------------
# prepare / validate / plan-update / approve
# ---------------------------------------------------------------------------


def cmd_prepare(args: argparse.Namespace) -> int:
    pre_code, preflight = _preflight_result()
    if pre_code != EXIT_OK:
        emit_result(preflight)
        return pre_code
    collect_args = argparse.Namespace(
        only=args.only,
        no_add=args.no_add,
        max_files=args.max_files,
        max_diff_lines_per_file=args.max_diff_lines_per_file,
    )
    col_code, payload = _collect_core(collect_args)
    if col_code != EXIT_OK:
        verbose_error = {**payload, "preflight": preflight}
        emit_for_args(args, payload, verbose_error)
        return col_code
    entries = payload["staged_files"]
    allowed_types = tuple(t.strip() for t in args.allowed_types.split(",") if t.strip())
    plan = _draft_plan_from_entries(entries, args.max_length)
    plan_path = Path(payload["plan_path"])
    plan_sha = _write_plan(plan_path, plan)
    temp_dir = Path(payload["temp_dir"])
    session, err = _load_managed_session(temp_dir)
    if err is not None or session is None:
        emit_result(err or _error(CODE_SESSION_INVALID, "Could not load new session."))
        return EXIT_UNMANAGED_TEMP
    session["plan_sha256"] = plan_sha
    _save_session(temp_dir, session)
    manifest, _ = _load_staging_manifest(temp_dir)
    ok, errors, file_count = _validate_plan_core(
        plan,
        allowed_types=allowed_types,
        max_length=args.max_length,
        staged_entries=_manifest_entries(manifest or {}),
    )
    if not ok:
        emit_result({
            "status": "invalid", "code": "AUTO_PLAN_INVALID", "errors": errors,
            "preflight": preflight, "temp_dir": payload["temp_dir"], "plan_path": payload["plan_path"],
        })
        return EXIT_PLAN_INVALID
    verbose_payload = {
        **payload,
        "auto_plan": True,
        "plan": plan,
        "preflight": preflight,
        "validate": {"status": "ok", "groups": len(plan["groups"]), "files": file_count},
        "plan_sha256": plan_sha,
        "session_state": session["state"],
    }
    compact = _compact_collect_payload(payload, include_diff_meta=args.max_files > 0)
    compact.update({
        "branch": preflight.get("branch"),
        "author": preflight.get("author"),
        "remote_info": preflight.get("remote_info"),
        "plan": plan,
    })
    emit_for_args(args, compact, verbose_payload)
    return EXIT_OK


def cmd_validate(args: argparse.Namespace) -> int:
    temp_dir = Path(args.temp_dir)
    allowed_types = tuple(t.strip() for t in args.allowed_types.split(",") if t.strip())
    session, manifest, plan, entries, err = _load_validated_context(
        temp_dir,
        allowed_types=allowed_types,
        max_length=args.max_length,
        check_freshness=not args.skip_staging_check,
    )
    if err is not None:
        emit_result(err)
        if err.get("code") in {CODE_STALE_HEAD, CODE_STALE_INDEX, CODE_SNAPSHOT_MISSING, CODE_SNAPSHOT_INVALID}:
            return EXIT_STALE
        if err.get("code") in {CODE_UNMANAGED_TEMP_DIR, CODE_SESSION_MISSING, CODE_SESSION_INVALID}:
            return EXIT_UNMANAGED_TEMP
        return EXIT_PLAN_INVALID
    assert session is not None and plan is not None
    plan_sha = _sha256_file(_plan_path(temp_dir))
    if session.get("plan_sha256") != plan_sha:
        emit_result(_error(
            CODE_STALE_PLAN,
            "Plan file changed outside `prepare`/`plan-update`; validation refused.",
            registered_plan_sha256=session.get("plan_sha256"), current_plan_sha256=plan_sha,
        ))
        return EXIT_STALE
    verbose_payload = {
        "status": "ok", "groups": len(plan["groups"]), "files": len([p for g in plan["groups"] for p in g.get("files", [])]),
        "plan": plan, "plan_sha256": plan_sha, "session_state": session["state"],
    }
    compact = {k: verbose_payload[k] for k in ("status", "groups", "files", "session_state")}
    emit_for_args(args, compact, verbose_payload)
    return EXIT_OK


def cmd_plan_update(args: argparse.Namespace) -> int:
    temp_dir = Path(args.temp_dir)
    session, session_err = _load_managed_session(temp_dir)
    if session_err is not None or session is None:
        emit_result(session_err or _error(CODE_SESSION_INVALID, "Invalid session."))
        return EXIT_UNMANAGED_TEMP
    state_err = _require_state(session, [STATE_PREPARED])
    if state_err is not None:
        emit_result(state_err)
        return EXIT_INVALID_STATE
    stale = _check_snapshot_freshness(temp_dir, session)
    if stale is not None:
        emit_result(stale)
        return EXIT_STALE
    current, plan_err = _load_plan(_plan_path(temp_dir))
    if getattr(args, "plan_file", None) is not None:
        try:
            candidate = json.loads(Path(args.plan_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            emit_result({"status": "invalid", "code": CODE_PLAN_INVALID, "errors": [{"code": "PLAN_FILE_INVALID", "detail": str(exc)}]})
            return EXIT_PLAN_INVALID
    elif args.plan_json is not None:
        try:
            if args.plan_json == "-":
                candidate = json.load(sys.stdin)
            else:
                candidate = json.loads(args.plan_json)
        except (OSError, json.JSONDecodeError) as exc:
            emit_result({"status": "invalid", "code": CODE_PLAN_INVALID, "errors": [{"code": "PLAN_JSON_INVALID", "detail": str(exc)}]})
            return EXIT_PLAN_INVALID
    else:
        if plan_err is not None or current is None:
            emit_result(plan_err or _error("PLAN_FILE_MISSING", "Plan missing."))
            return EXIT_PLAN_INVALID
        current_sha = _sha256_file(_plan_path(temp_dir))
        if current_sha != session.get("plan_sha256"):
            emit_result(_error(
                CODE_STALE_PLAN,
                "Plan file changed outside `prepare`/`plan-update`; message update refused.",
                registered_plan_sha256=session.get("plan_sha256"), current_plan_sha256=current_sha,
            ))
            return EXIT_STALE
        candidate = json.loads(json.dumps(current))

    if args.message:
        by_id = {str(g.get("id", i + 1)): g for i, g in enumerate(candidate.get("groups", [])) if isinstance(g, dict)}
        for spec in args.message:
            if "=" not in spec:
                emit_result({"status": "invalid", "code": CODE_PLAN_INVALID, "errors": [{"code": "MESSAGE_UPDATE_FORMAT", "value": spec}]})
                return EXIT_PLAN_INVALID
            gid, text = spec.split("=", 1)
            group = by_id.get(gid)
            if group is None:
                emit_result({"status": "invalid", "code": CODE_PLAN_INVALID, "errors": [{"code": "GROUP_NOT_FOUND", "group_id": gid}]})
                return EXIT_PLAN_INVALID
            group["message"] = text

    manifest, manifest_err = _load_staging_manifest(temp_dir)
    if manifest_err is not None or manifest is None:
        emit_result(manifest_err or _error("MANIFEST_MISSING", "Manifest missing."))
        return EXIT_PLAN_INVALID
    allowed_types = tuple(t.strip() for t in args.allowed_types.split(",") if t.strip())
    ok, errors, file_count = _validate_plan_core(
        candidate,
        allowed_types=allowed_types,
        max_length=args.max_length,
        staged_entries=_manifest_entries(manifest),
    )
    if not ok:
        emit_result({"status": "invalid", "code": CODE_PLAN_INVALID, "errors": errors})
        return EXIT_PLAN_INVALID

    plan_sha = _write_plan(_plan_path(temp_dir), candidate)
    session["plan_sha256"] = plan_sha
    session["approved_plan_sha256"] = None
    session["plan_revision"] = int(session.get("plan_revision", 0)) + 1
    _save_session(temp_dir, session)
    verbose_payload = {
        "status": "ok", "plan": candidate, "groups": len(candidate["groups"]), "files": file_count,
        "plan_sha256": plan_sha, "plan_revision": session["plan_revision"], "session_state": session["state"],
    }
    compact = {k: verbose_payload[k] for k in ("status", "plan", "groups", "files", "session_state")}
    emit_for_args(args, compact, verbose_payload)
    return EXIT_OK


def cmd_approve(args: argparse.Namespace) -> int:
    temp_dir = Path(args.temp_dir)
    initial_session, initial_err = _load_managed_session(temp_dir)
    if initial_err is not None or initial_session is None:
        emit_result(initial_err or _error(CODE_SESSION_INVALID, "Invalid session."))
        return EXIT_UNMANAGED_TEMP
    state_err = _require_state(initial_session, [STATE_PREPARED])
    if state_err is not None:
        emit_result(state_err)
        return EXIT_INVALID_STATE
    plan_path = _plan_path(temp_dir)
    if plan_path.exists() and _sha256_file(plan_path) != initial_session.get("plan_sha256"):
        emit_result(_error(CODE_STALE_PLAN, "Plan file changed outside the plan-update flow."))
        return EXIT_STALE
    allowed_types = tuple(t.strip() for t in args.allowed_types.split(",") if t.strip())
    session, _manifest, plan, _entries, err = _load_validated_context(
        temp_dir, allowed_types=allowed_types, max_length=args.max_length, check_freshness=True,
    )
    if err is not None:
        emit_result(err)
        if err.get("code") in {CODE_STALE_HEAD, CODE_STALE_INDEX, CODE_SNAPSHOT_MISSING, CODE_SNAPSHOT_INVALID}:
            return EXIT_STALE
        if err.get("code") in {CODE_UNMANAGED_TEMP_DIR, CODE_SESSION_MISSING, CODE_SESSION_INVALID}:
            return EXIT_UNMANAGED_TEMP
        return EXIT_PLAN_INVALID
    assert session is not None and plan is not None
    plan_sha = _sha256_file(_plan_path(temp_dir))
    # Direct writes are detected: approval accepts only the plan hash registered
    # by prepare/plan-update/validate.
    if plan_sha != session.get("plan_sha256"):
        emit_result(_error(CODE_STALE_PLAN, "Plan file changed outside the plan-update flow."))
        return EXIT_STALE
    session["state"] = STATE_APPROVED
    session["approved_plan_sha256"] = plan_sha
    session["approved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _save_session(temp_dir, session)
    verbose_payload = {
        "status": "ok", "session_state": STATE_APPROVED, "plan_sha256": plan_sha,
        "groups": len(plan["groups"]),
    }
    compact = {k: verbose_payload[k] for k in ("status", "session_state", "groups")}
    emit_for_args(args, compact, verbose_payload)
    return EXIT_OK


# ---------------------------------------------------------------------------
# Execute from immutable snapshot
# ---------------------------------------------------------------------------


def _format_git_timestamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _perform_rollback(head_before: Optional[str], commits_done: int) -> tuple[bool, Optional[str]]:
    if commits_done == 0:
        return True, None
    try:
        if head_before is None:
            run_git(["update-ref", "-d", "HEAD"])
        else:
            run_git(["reset", "--soft", head_before])
        return True, None
    except subprocess.CalledProcessError as exc:
        return False, (exc.stderr or "").strip() or str(exc)


def _build_group_index(
    group_index: Path,
    *,
    head_exists: bool,
    commit_paths: Sequence[str],
    snapshot_index: Path,
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    try:
        if group_index.exists():
            group_index.unlink()
    except OSError as exc:
        return None, _error("GROUP_INDEX_INIT_FAILED", "Could not reset temporary commit index.", detail=str(exc))
    group_env = {"GIT_INDEX_FILE": str(group_index)}
    read_args = ["read-tree", "HEAD"] if head_exists else ["read-tree", "--empty"]
    read = run_git(read_args, env=group_env, check=False)
    if read.returncode != 0:
        return None, _error("GROUP_INDEX_INIT_FAILED", "Could not initialize temporary commit index.", git_stderr=(read.stderr or "").strip())
    snapshot_env = {"GIT_INDEX_FILE": str(snapshot_index)}
    records = _snapshot_index_records(snapshot_env)
    info_lines: list[str] = []
    removes: list[str] = []
    for path in commit_paths:
        rec = records.get(path)
        if rec is None:
            removes.append(path)
        else:
            mode, oid = rec
            info_lines.append(f"{mode} {oid} 0\t{path}\0")
    if info_lines:
        add = run_git(["update-index", "-z", "--index-info"], env=group_env, input_text="".join(info_lines), check=False)
        if add.returncode != 0:
            return None, _error("GROUP_INDEX_UPDATE_FAILED", "Could not apply frozen blob to temporary commit index.", git_stderr=(add.stderr or "").strip())
    if removes:
        rm = run_git(["update-index", "--force-remove", "-z", "--stdin"], env=group_env, input_text="\0".join(removes) + "\0", check=False)
        if rm.returncode != 0:
            return None, _error("GROUP_INDEX_UPDATE_FAILED", "Could not apply deletion to temporary commit index.", git_stderr=(rm.stderr or "").strip())
    tree, tree_err = _index_tree_oid(group_env)
    if tree is None:
        return None, _error("GROUP_INDEX_WRITE_FAILED", "Could not write temporary commit tree.", git_stderr=tree_err)
    return tree, None


def cmd_execute(args: argparse.Namespace) -> int:
    temp_dir = Path(args.temp_dir)
    session, session_err = _load_managed_session(temp_dir)
    if session_err is not None or session is None:
        emit_result(session_err or _error(CODE_SESSION_INVALID, "Invalid session."))
        return EXIT_UNMANAGED_TEMP

    if args.confirm:
        state_err = _require_state(session, [STATE_APPROVED])
        if state_err is not None:
            emit_result(state_err)
            return EXIT_INVALID_STATE
        plan_path = _plan_path(temp_dir)
        if plan_path.exists() and _sha256_file(plan_path) != session.get("approved_plan_sha256"):
            emit_result(_error(CODE_STALE_PLAN, "The plan changed after approval; execute refused."))
            return EXIT_STALE
    else:
        state_err = _require_state(session, [STATE_PREPARED, STATE_APPROVED])
        if state_err is not None:
            emit_result(state_err)
            return EXIT_INVALID_STATE

    allowed_types = tuple(t.strip() for t in args.allowed_types.split(",") if t.strip())
    _s, manifest, plan, entries, context_err = _load_validated_context(
        temp_dir, allowed_types=allowed_types, max_length=args.max_length, check_freshness=True,
    )
    if context_err is not None:
        emit_result(context_err)
        if context_err.get("code") in {CODE_STALE_HEAD, CODE_STALE_INDEX, CODE_STALE_PLAN, CODE_SNAPSHOT_MISSING, CODE_SNAPSHOT_INVALID}:
            return EXIT_STALE
        return EXIT_PLAN_INVALID
    assert manifest is not None and plan is not None

    plan_sha = _sha256_file(_plan_path(temp_dir))
    head_before, head_was_empty = _current_head()
    batch_ts_iso: Optional[str] = None
    commit_env_base: dict[str, str] = {}
    if not args.natural_timestamps:
        batch_ts_iso = _format_git_timestamp(datetime.now(timezone.utc))
        commit_env_base.update({"GIT_AUTHOR_DATE": batch_ts_iso, "GIT_COMMITTER_DATE": batch_ts_iso})

    if not args.confirm:
        emit_result({
            "status": "dry_run", "session_state": session["state"],
            "head_before": head_before, "synchronized_timestamp": batch_ts_iso,
            "groups": [
                {
                    "id": g.get("id", i + 1), "message": g.get("message"), "files": g.get("files", []),
                    "commit_paths": _expand_commit_paths(g.get("files", []), entries),
                }
                for i, g in enumerate(plan["groups"])
            ],
        })
        return EXIT_OK

    snapshot_index = _snapshot_index_path(temp_dir)
    created: list[dict[str, Any]] = []
    total = len(plan["groups"])
    group_index = temp_dir / "execute-group.index"

    for idx, group in enumerate(plan["groups"], start=1):
        gid = group.get("id", idx)
        message = str(group["message"])
        commit_paths = _expand_commit_paths(group.get("files", []), entries)
        current_head, empty_now = _current_head()
        expected_tree, build_err = _build_group_index(
            group_index,
            head_exists=not empty_now,
            commit_paths=commit_paths,
            snapshot_index=snapshot_index,
        )
        if build_err is not None or expected_tree is None:
            rollback_ok, rollback_err = _perform_rollback(head_before, len(created))
            session["state"] = STATE_FAILED
            session["failure_code"] = build_err.get("code") if build_err else "GROUP_INDEX_BUILD_FAILED"
            _save_session(temp_dir, session)
            emit_result({
                "status": "failed", "code": session["failure_code"], "detail": build_err,
                "failed_group": {"id": gid, "index": idx, "total": total},
                "commits_done": created,
                "rollback": {"ok": rollback_ok, "reverted_count": len(created), "head_restored_to": head_before, "error": rollback_err},
                "session_state": STATE_FAILED,
            })
            return EXIT_ROLLBACK_FAILED if not rollback_ok else EXIT_COMMIT_FAILED

        commit_env = dict(commit_env_base)
        commit_env["GIT_INDEX_FILE"] = str(group_index)
        commit_res = run_git(["commit", "-m", message], env=commit_env, check=False)
        if commit_res.returncode != 0:
            stderr = (commit_res.stderr or "").strip()
            is_hook = "hook" in stderr.lower() or "pre-commit" in stderr.lower() or "commit-msg" in stderr.lower()
            rollback_ok, rollback_err = _perform_rollback(head_before, len(created))
            session["state"] = STATE_FAILED
            session["failure_code"] = "HOOK_BLOCKED" if is_hook else "COMMIT_FAILED"
            _save_session(temp_dir, session)
            emit_result({
                "status": "failed", "code": session["failure_code"],
                "failed_group": {"id": gid, "index": idx, "total": total, "message": message, "files": commit_paths},
                "git_stderr": stderr, "commits_done": created,
                "rollback": {"ok": rollback_ok, "reverted_count": len(created), "head_restored_to": head_before, "head_was_empty": head_was_empty, "error": rollback_err},
                "session_state": STATE_FAILED,
            })
            if not rollback_ok:
                return EXIT_ROLLBACK_FAILED
            return EXIT_HOOK_BLOCKED if is_hook else EXIT_COMMIT_FAILED

        sha = run_git(["rev-parse", "HEAD"]).stdout.strip()
        actual_tree = run_git(["rev-parse", "HEAD^{tree}"]).stdout.strip()
        if actual_tree != expected_tree:
            rollback_ok, rollback_err = _perform_rollback(head_before, len(created) + 1)
            session["state"] = STATE_FAILED
            session["failure_code"] = CODE_COMMIT_CONTENT_MISMATCH
            _save_session(temp_dir, session)
            emit_result({
                "status": "failed", "code": CODE_COMMIT_CONTENT_MISMATCH,
                "message": "A hook or external process changed commit content; the batch was rolled back.",
                "failed_group": {"id": gid, "index": idx, "total": total},
                "expected_tree": expected_tree, "actual_tree": actual_tree,
                "commits_done": created,
                "rollback": {"ok": rollback_ok, "reverted_count": len(created) + 1, "head_restored_to": head_before, "error": rollback_err},
                "session_state": STATE_FAILED,
            })
            return EXIT_ROLLBACK_FAILED if not rollback_ok else EXIT_COMMIT_FAILED

        info = {"index": idx, "group_id": gid, "sha": sha, "message": message, "tree": actual_tree}
        created.append(info)

    # Make the real index match committed HEAD while leaving working-tree edits
    # made after prepare untouched/uncommitted.
    reset = run_git(["reset", "--mixed", "--quiet", "HEAD"], check=False)
    if reset.returncode != 0:
        rollback_ok, rollback_err = _perform_rollback(head_before, len(created))
        session["state"] = STATE_FAILED
        session["failure_code"] = "REAL_INDEX_RESET_FAILED"
        _save_session(temp_dir, session)
        emit_result({
            "status": "failed", "code": "REAL_INDEX_RESET_FAILED", "git_stderr": (reset.stderr or "").strip(),
            "rollback": {"ok": rollback_ok, "reverted_count": len(created), "head_restored_to": head_before, "error": rollback_err},
            "session_state": STATE_FAILED,
        })
        return EXIT_ROLLBACK_FAILED if not rollback_ok else EXIT_COMMIT_FAILED

    head_after, _ = _current_head()
    branch_after = _current_branch()
    session["state"] = STATE_EXECUTED
    session["executed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    session["executed_commits"] = created
    session["head_after"] = head_after
    session["branch_after"] = branch_after
    _save_session(temp_dir, session)

    verbose_payload = {
        "status": "ok", "commits": created, "count": len(created),
        "synchronized_timestamp": batch_ts_iso, "head_before": head_before, "head_after": head_after,
        "branch": branch_after, "author": _get_author(),
        "remote_info": _get_remote_info(branch_after, is_empty=False),
        "temp_dir": _as_posix(temp_dir), "temp_cleaned": False,
        "session_state": STATE_EXECUTED,
        "snapshot_committed": True,
    }
    compact_commits = [
        {k: item[k] for k in ("index", "group_id", "sha", "message") if k in item}
        for item in created
    ]
    compact = {
        "status": "ok", "commits": compact_commits, "count": len(created),
        "synchronized_timestamp": batch_ts_iso, "branch": branch_after,
        "remote_info": verbose_payload["remote_info"], "session_state": STATE_EXECUTED,
    }
    emit_for_args(args, compact, verbose_payload)
    return EXIT_OK


# ---------------------------------------------------------------------------
# Push / cleanup / repo mutation helpers
# ---------------------------------------------------------------------------


def cmd_push(args: argparse.Namespace) -> int:
    session: Optional[dict[str, Any]] = None
    temp_dir: Optional[Path] = Path(args.temp_dir) if args.temp_dir else None
    if temp_dir is not None:
        session, session_err = _load_managed_session(temp_dir)
        if session_err is not None or session is None:
            emit_result(session_err or _error(CODE_SESSION_INVALID, "Invalid session."))
            return EXIT_UNMANAGED_TEMP
        state_err = _require_state(session, [STATE_EXECUTED])
        if state_err is not None:
            emit_result(state_err)
            return EXIT_INVALID_STATE
        current_head, _ = _current_head()
        if current_head != session.get("head_after"):
            emit_result(_error(CODE_STALE_HEAD, "HEAD changed after execute; push refused for this session.", executed_head=session.get("head_after"), current_head=current_head))
            return EXIT_STALE

    push_argv: list[str] = ["push"]
    if args.set_upstream:
        push_argv.append("--set-upstream")
    push_argv.extend([args.remote, args.branch])
    result = run_git(push_argv, check=False)
    stderr = (result.stderr or "").strip()
    stdout = (result.stdout or "").strip()
    if result.returncode != 0:
        emit_result({
            "status": "failed", "code": "PUSH_FAILED", "remote": args.remote, "branch": args.branch,
            "set_upstream": args.set_upstream, "git_stderr": stderr, "git_stdout": stdout,
            "exit_code": result.returncode, **({"session_state": session["state"]} if session else {}),
        })
        return EXIT_PUSH_FAILED

    payload: dict[str, Any] = {
        "status": "ok", "remote": args.remote, "branch": args.branch,
        "set_upstream": args.set_upstream, "git_stderr": stderr, "git_stdout": stdout,
    }
    if session is not None and temp_dir is not None:
        session["state"] = STATE_PUSHED
        session["pushed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        session["push"] = {"remote": args.remote, "branch": args.branch, "set_upstream": args.set_upstream}
        _save_session(temp_dir, session)
        payload["session_state"] = STATE_PUSHED
        payload["temp_dir"] = _as_posix(temp_dir)
    compact = {k: payload[k] for k in ("status", "remote", "branch", "set_upstream", "session_state") if k in payload}
    emit_for_args(args, compact, payload)
    return EXIT_OK


def cmd_cleanup(args: argparse.Namespace) -> int:
    temp_dir = Path(args.temp_dir)
    if not temp_dir.exists():
        verbose_payload = {"status": "noop", "code": "SESSION_ALREADY_GONE", "message": "Session directory does not exist.", "path": _as_posix(temp_dir)}
        emit_for_args(args, {"status": "noop", "code": "SESSION_ALREADY_GONE"}, verbose_payload)
        return EXIT_OK
    cleaned, err = _cleanup_temp_dir(temp_dir)
    if err is not None:
        emit_result(err)
        return EXIT_UNMANAGED_TEMP if err.get("code") == CODE_UNMANAGED_TEMP_DIR else 1
    verbose_payload = {"status": "ok", "path": _as_posix(temp_dir), "temp_cleaned": cleaned}
    emit_for_args(args, {"status": "ok", "temp_cleaned": cleaned}, verbose_payload)
    return EXIT_OK


def cmd_set_author(args: argparse.Namespace) -> int:
    name = args.name.strip()
    email = args.email.strip()
    if not name or not email:
        emit_result(_error("INVALID_AUTHOR", "Both --name and --email must be non-empty."))
        return 2
    run_git(["config", "user.name", name])
    run_git(["config", "user.email", email])
    emit_result({"status": "ok", "scope": "local", "author": {"name": name, "email": email}})
    return EXIT_OK


def cmd_create_branch(args: argparse.Namespace) -> int:
    name = args.name.strip()
    if not name:
        emit_result(_error("INVALID_NAME", "Branch name is empty."))
        return EXIT_BRANCH_INVALID
    fmt = run_git(["check-ref-format", "--branch", name], check=False)
    if fmt.returncode != 0:
        emit_result(_error("INVALID_NAME", "Invalid git branch name.", git_stderr=(fmt.stderr or "").strip()))
        return EXIT_BRANCH_INVALID
    exists = run_git(["show-ref", "--verify", "--quiet", f"refs/heads/{name}"], check=False)
    if exists.returncode == 0:
        emit_result(_error("BRANCH_EXISTS", f"Branch `{name}` already exists.", name=name))
        return EXIT_BRANCH_EXISTS
    co = run_git(["checkout", "-b", name], check=False)
    if co.returncode != 0:
        emit_result(_error("CHECKOUT_FAILED", "Could not create branch.", name=name, git_stderr=(co.stderr or "").strip(), exit_code=co.returncode))
        return EXIT_CHECKOUT_FAILED
    emit_result({"status": "ok", "branch": name})
    return EXIT_OK


def cmd_unstage(args: argparse.Namespace) -> int:
    paths = [p for p in args.path if p]
    if not paths:
        emit_result(_error("NO_PATHS", "Pass at least one --path."))
        return 2
    unstaged: list[str] = []
    failed: list[dict[str, str]] = []
    for path in paths:
        rm = run_git(["rm", "--cached", "--quiet", "--", path], check=False)
        if rm.returncode != 0:
            failed.append({"path": path, "git_stderr": (rm.stderr or "").strip()})
        else:
            unstaged.append(path)
    emit_result({"status": "ok" if not failed else "partial", "unstaged": unstaged, "failed": failed})
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _add_plan_policy_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--allowed-types", type=str, default=",".join(ALLOWED_TYPES_DEFAULT))
    parser.add_argument("--max-length", type=int, default=MAX_MESSAGE_LENGTH_DEFAULT)


def _add_result_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--verbose-result", action="store_true",
        help="Emit diagnostic/internal result fields; default output is compact for agent context efficiency.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="commit_tool",
        description="Deterministic semantic commit orchestrator with immutable approved snapshots.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exit codes:\n"
            "  0 success\n  10 not a repository\n  11 git operation in progress\n"
            "  12 nothing to commit\n  20 invalid plan\n  21 stale snapshot/plan\n"
            "  22 invalid session state\n  23 unmanaged temp directory\n  24 snapshot error\n"
            "  30 commit failed (rollback attempted)\n  31 rollback failed\n"
            "  40 hook blocked commit\n  50 push failed\n"
            "  60 invalid branch\n  61 branch exists\n  62 checkout failed\n"
        ),
    )
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="subcommand")

    sp = sub.add_parser("preflight")
    _add_result_args(sp)
    sp.set_defaults(func=cmd_preflight)

    sp = sub.add_parser("prepare", help="Preflight + git add -A + immutable snapshot + auto plan + validate.")
    _add_result_args(sp)
    stage = sp.add_mutually_exclusive_group()
    stage.add_argument("--no-add", action="store_true", help="Existing compatibility escape hatch: skip implicit git add -A.")
    stage.add_argument("--only", action="append", metavar="PATH", help="Stage only this repo-relative path (repeatable) instead of git add -A.")
    sp.add_argument("--max-files", type=int, default=0)
    sp.add_argument("--max-diff-lines-per-file", type=int, default=MAX_DIFF_LINES_PER_FILE_DEFAULT)
    _add_plan_policy_args(sp)
    sp.set_defaults(func=cmd_prepare)

    sp = sub.add_parser("collect", help="Stage all by default and create an immutable snapshot session.")
    _add_result_args(sp)
    sp.add_argument("--no-add", action="store_true")
    sp.add_argument("--max-files", type=int, default=MAX_FILES_DEFAULT)
    sp.add_argument("--max-diff-lines-per-file", type=int, default=MAX_DIFF_LINES_PER_FILE_DEFAULT)
    sp.set_defaults(func=cmd_collect)

    sp = sub.add_parser("validate", help="Validate plan + current snapshot freshness.")
    _add_result_args(sp)
    sp.add_argument("--temp-dir", required=True)
    sp.add_argument("--skip-staging-check", action="store_true", help="Validate plan against manifest without comparing current index; execute never skips freshness.")
    _add_plan_policy_args(sp)
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("plan-update", help="Atomically update and validate commit-plan.json; never edit the plan file directly.")
    _add_result_args(sp)
    sp.add_argument("--temp-dir", required=True)
    sp.add_argument("--plan-json", help="Complete replacement plan as JSON.")
    sp.add_argument("--plan-file", help="Complete replacement plan as JSON file path.")
    sp.add_argument("--message", action="append", help="Reword one group as ID=message; repeatable.")
    _add_plan_policy_args(sp)
    sp.set_defaults(func=cmd_plan_update)

    sp = sub.add_parser("approve", help="Bind user approval to the current plan hash + immutable snapshot.")
    _add_result_args(sp)
    sp.add_argument("--temp-dir", required=True)
    _add_plan_policy_args(sp)
    sp.set_defaults(func=cmd_approve)

    sp = sub.add_parser("execute", help="Commit approved groups from the frozen index snapshot.")
    _add_result_args(sp)
    sp.add_argument("--temp-dir", required=True)
    sp.add_argument("--confirm", action="store_true")
    sp.add_argument("--natural-timestamps", action="store_true")
    sp.add_argument("--yes-plan", action="store_true", help="Compatibility flag; managed sessions always execute the frozen approved plan.")
    _add_plan_policy_args(sp)
    sp.set_defaults(func=cmd_execute)

    sp = sub.add_parser("push", help="Push a branch; optionally advance an executed session to pushed.")
    _add_result_args(sp)
    sp.add_argument("--remote", required=True)
    sp.add_argument("--branch", required=True)
    sp.add_argument("--set-upstream", action="store_true")
    sp.add_argument("--temp-dir", help="Managed executed session; when supplied, successful push transitions it to `pushed`.")
    sp.set_defaults(func=cmd_push)

    sp = sub.add_parser("cleanup", help="Safely remove only a managed git-commit session directory.")
    _add_result_args(sp)
    sp.add_argument("--temp-dir", required=True)
    sp.set_defaults(func=cmd_cleanup)

    sp = sub.add_parser("set-author", help="Set repository-local user.name and user.email.")
    _add_result_args(sp)
    sp.add_argument("--name", required=True)
    sp.add_argument("--email", required=True)
    sp.set_defaults(func=cmd_set_author)

    sp = sub.add_parser("create-branch", help="Create a validated local branch; never pushes.")
    _add_result_args(sp)
    sp.add_argument("--name", required=True)
    sp.set_defaults(func=cmd_create_branch)

    sp = sub.add_parser("unstage", help="Remove selected paths from the index via git rm --cached.")
    _add_result_args(sp)
    sp.add_argument("--path", action="append", required=True)
    sp.set_defaults(func=cmd_unstage)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        emit_result(_error("GIT_NOT_INSTALLED", "git executable not found in PATH.", detail=str(exc)))
        return 1
    except subprocess.CalledProcessError as exc:
        emit_result(_error(
            "GIT_COMMAND_FAILED", "A git command failed unexpectedly.",
            argv=exc.cmd, exit_code=exc.returncode,
            stderr=(exc.stderr or "").strip() if isinstance(exc.stderr, str) else None,
        ))
        return 1


if __name__ == "__main__":
    sys.exit(main())
