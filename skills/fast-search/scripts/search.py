import sys

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import base64
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import time
import tempfile
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass
class SearchResult:
    path: str
    match_type: str  # "name", "extension", "content", "hybrid"
    line_number: Optional[int] = None
    line_content: Optional[str] = None
    file_size_bytes: Optional[int] = None
    is_dir: bool = False


@dataclass
class SearchStats:
    engine: str
    duration_ms: float
    total_matches: int
    scanned_path: str
    query_name: Optional[str] = None
    query_ext: Optional[str] = None
    query_content: Optional[str] = None


class EngineDetector:
    """Detects available high-performance search engines on the system."""

    @staticmethod
    def has_fd() -> Optional[str]:
        return shutil.which("fd") or shutil.which("fdfind")

    @staticmethod
    def has_rg() -> Optional[str]:
        return shutil.which("rg") or shutil.which("ripgrep")

    @staticmethod
    def has_rtk() -> Optional[str]:
        return shutil.which("rtk")


class HighPerformanceSearch:
    def __init__(
        self,
        base_path: str = ".",
        name_pattern: Optional[str] = None,
        extension: Optional[str] = None,
        content_pattern: Optional[str] = None,
        case_sensitive: bool = False,
        is_regex: bool = False,
        file_type: str = "any",  # "file", "dir", "any"
        include_hidden: bool = False,
        no_ignore: bool = False,
        max_results: int = 50,
        forced_engine: str = "auto",
    ):
        self.base_path = os.path.abspath(base_path)
        self.name_pattern = name_pattern
        self.extension = extension.lstrip(".") if extension else None
        self.content_pattern = content_pattern
        self.case_sensitive = case_sensitive
        self.is_regex = is_regex
        self.file_type = file_type
        self.include_hidden = include_hidden
        self.no_ignore = no_ignore
        self.max_results = max_results
        self.forced_engine = forced_engine.lower()

        self.fd_bin = EngineDetector.has_fd()
        self.rg_bin = EngineDetector.has_rg()

    def select_engine(self) -> str:
        if self.forced_engine != "auto":
            return self.forced_engine

        # If content search is requested, rg is King of speed
        if self.content_pattern:
            if self.rg_bin:
                return "ripgrep"
            return "python"

        # If only name/extension search is requested, fd is King of speed
        if self.fd_bin:
            return "fd"

        return "python"

    def execute(self) -> Tuple[List[SearchResult], SearchStats]:
        start_time = time.perf_counter()
        engine = self.select_engine()
        if engine == "ripgrep" and self.rg_bin:
            results = self._search_with_rg()
        elif engine == "fd" and self.fd_bin and not self.content_pattern:
            results = self._search_with_fd()
        elif self.forced_engine in ("auto", "python"):
            engine = "python-threaded"
            results = self._search_with_python()
        else:
            raise ValueError(f"Engine '{engine}' unavailable or incompatible with this query")

        duration_ms = (time.perf_counter() - start_time) * 1000.0
        stats = SearchStats(
            engine=engine,
            duration_ms=round(duration_ms, 2),
            total_matches=len(results),
            scanned_path=self.base_path,
            query_name=self.name_pattern,
            query_ext=self.extension,
            query_content=self.content_pattern,
        )

        return results, stats

    def _search_with_fd(self) -> List[SearchResult]:
        """Search files using ultra-fast fd binary."""
        cmd = [self.fd_bin, "--color=never", "--absolute-path"]

        # Type filter
        if self.file_type == "file":
            cmd.extend(["-t", "f"])
        elif self.file_type == "dir":
            cmd.extend(["-t", "d"])

        # Hidden & ignore flags
        if self.include_hidden:
            cmd.append("-H")
        if self.no_ignore:
            cmd.append("-I")

        # Case sensitivity
        if self.case_sensitive:
            cmd.append("-s")
        else:
            cmd.append("-i")

        # Extension filter
        if self.extension:
            # Split comma separated extensions if any
            exts = [e.strip().lstrip(".") for e in self.extension.split(",")]
            for ext in exts:
                cmd.extend(["-e", ext])

        # Max results limit to speed up early exit
        if self.max_results:
            cmd.extend(["--max-results", str(self.max_results)])

        # Pattern
        if self.name_pattern:
            if not self.is_regex:
                # Treat ordinary names literally.
                cmd.extend(["--fixed-strings", "--", self.name_pattern])
            else:
                cmd.extend(["--", self.name_pattern])
        else:
            cmd.extend(["--", "."])

        cmd.append(self.base_path)
        cmd.insert(1, "--print0")

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

        if proc.returncode != 0:
            raise ValueError(proc.stderr.strip() or f"fd exited with code {proc.returncode}")

        results = []
        for line in proc.stdout.split("\0"):
            if not line:
                continue
            is_dir = os.path.isdir(line)
            size = None
            try:
                if not is_dir:
                    size = os.path.getsize(line)
            except OSError:
                pass

            results.append(
                SearchResult(
                    path=line,
                    match_type="name_or_ext",
                    is_dir=is_dir,
                    file_size_bytes=size,
                )
            )

        return results

    def _search_with_rg(self) -> List[SearchResult]:
        """Keep rg's traversal rules and stop once enough matching lines arrive."""
        if self.file_type == "dir":
            raise ValueError("Content search requires files")
        cmd = [self.rg_bin, "--json", "--line-number", "--no-config"]
        flags = 0 if self.case_sensitive else re.IGNORECASE
        cmd.append("-s" if self.case_sensitive else "-i")
        if not self.is_regex:
            cmd.append("-F")
        if self.include_hidden:
            cmd.append("--hidden")
        if self.no_ignore:
            cmd.append("--no-ignore")
        if self.extension:
            for ext in self.extension.split(","):
                cmd.extend(["--iglob", f"*.{ext.strip().lstrip('.')}"])
        name_filter = None
        if self.name_pattern:
            pattern = self.name_pattern if self.is_regex else re.escape(self.name_pattern)
            name_filter = re.compile(pattern, flags)
        cmd.extend(["--", self.content_pattern, self.base_path])

        results = []
        # A file for stderr avoids blocking on a full stderr pipe during traversal.
        with tempfile.TemporaryFile() as errors:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors) as proc:
                try:
                    for line in proc.stdout:
                        event = json.loads(line)
                        if event["type"] != "match":
                            continue
                        match = event["data"]
                        path = self._rg_text(match["path"])
                        if name_filter and not name_filter.search(os.path.basename(path)):
                            continue
                        results.append(SearchResult(
                            path=path,
                            match_type="content",
                            line_number=match["line_number"],
                            line_content=self._rg_text(match["lines"]).rstrip("\r\n"),
                        ))
                        if self.max_results and len(results) >= self.max_results:
                            if proc.poll() is None:
                                proc.terminate()
                                proc.wait()
                                return results
                            break
                    status = proc.wait()
                    errors.seek(0)
                    diagnostic = errors.read().decode("utf-8", "replace").strip()
                    if status not in (0, 1):
                        raise ValueError(diagnostic or f"rg exited with code {status}")
                    if diagnostic:
                        print(diagnostic, file=sys.stderr)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        return results

    @staticmethod
    def _rg_text(value):
        if "text" in value:
            return value["text"]
        return os.fsdecode(base64.b64decode(value["bytes"]))

    def _search_with_python(self) -> List[SearchResult]:
        """High-performance multi-threaded pure Python search."""
        results: List[SearchResult] = []
        name_re = None
        if self.name_pattern:
            pattern = self.name_pattern if self.is_regex else re.escape(self.name_pattern)
            flags = 0 if self.case_sensitive else re.IGNORECASE
            name_re = re.compile(pattern, flags)

        content_re = None
        if self.content_pattern:
            pattern = self.content_pattern if self.is_regex else re.escape(self.content_pattern)
            flags = 0 if self.case_sensitive else re.IGNORECASE
            content_re = re.compile(pattern, flags)

        target_exts = set()
        if self.extension:
            target_exts = {e.strip().lstrip(".").lower() for e in self.extension.split(",")}

        files_to_check: List[str] = []
        dirs_to_visit = deque([self.base_path])
        if self.content_pattern and os.path.isfile(self.base_path):
            dirs_to_visit.clear()
            path = Path(self.base_path)
            if (not target_exts or path.suffix[1:].lower() in target_exts) and (
                not name_re or name_re.search(path.name)
            ):
                files_to_check.append(self.base_path)

        ignored_dir_names = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode"}

        while dirs_to_visit:
            current_dir = dirs_to_visit.popleft()
            try:
                with os.scandir(current_dir) as it:
                    for entry in it:
                        try:
                            if not self.include_hidden and entry.name.startswith("."):
                                continue

                            if entry.is_dir(follow_symlinks=False):
                                if not self.no_ignore and entry.name in ignored_dir_names:
                                    continue

                                if self.file_type in ("dir", "any"):
                                    dir_ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
                                    ext_matches = (not target_exts) or (dir_ext in target_exts)
                                    name_matches = (name_re is None) or bool(name_re.search(entry.name))
                                    if ext_matches and name_matches and not self.content_pattern and (self.file_type == "dir" or not target_exts):
                                        results.append(
                                            SearchResult(
                                                path=entry.path,
                                                match_type="name",
                                                is_dir=True,
                                            )
                                        )
                                        if self.max_results and len(results) >= self.max_results:
                                            return results

                                dirs_to_visit.append(entry.path)

                            elif entry.is_file(follow_symlinks=False):
                                if self.file_type in ("file", "any"):
                                    if target_exts:
                                        file_ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
                                        if file_ext not in target_exts:
                                            continue

                                    if name_re and not name_re.search(entry.name):
                                        continue

                                    if self.content_pattern:
                                        files_to_check.append(entry.path)
                                    else:
                                        try:
                                            size = entry.stat().st_size
                                        except OSError:
                                            size = None
                                        results.append(
                                            SearchResult(
                                                path=entry.path,
                                                match_type="name_or_ext",
                                                is_dir=False,
                                                file_size_bytes=size,
                                            )
                                        )
                                        if self.max_results and len(results) >= self.max_results:
                                            return results
                        except OSError as exc:
                            print(exc, file=sys.stderr)
            except OSError as exc:
                print(exc, file=sys.stderr)

        if self.content_pattern and files_to_check:
            def scan_file_content(file_path: str) -> List[SearchResult]:
                file_results = []
                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        for line_idx, line in enumerate(f, 1):
                            if content_re.search(line):
                                file_results.append(
                                    SearchResult(
                                        path=file_path,
                                        match_type="content",
                                        line_number=line_idx,
                                        line_content=line.strip(),
                                        is_dir=False,
                                    )
                                )
                                if self.max_results and len(file_results) >= self.max_results:
                                    break
                except OSError as exc:
                    print(exc, file=sys.stderr)
                return file_results

            workers = min(32, (os.cpu_count() or 4) * 4)
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
                for start in range(0, len(files_to_check), workers):
                    batch = files_to_check[start : start + workers]
                    for matches in executor.map(scan_file_content, batch):
                        results.extend(matches)
                        if self.max_results and len(results) >= self.max_results:
                            return results[: self.max_results]

        return results


def config_paths(name, home):
    """Known installation locations only. Preserve each alias and its real target."""
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        raise ValueError("Expected a single skill or agent name")
    roots = [home / folder for folder in (
        ".agents", ".codex", ".claude", ".gemini", ".gemini/config",
        ".gemini/antigravity-cli", ".antigravity",
    )]
    paths = []
    for root in roots:
        for filename in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            paths.append(root / filename)
        for ext in (".toml", ".md", ".yaml", ".json"):
            paths.append(root / "agents" / (name + ext))
        skill = root / "skills" / name
        paths.append(skill if skill.is_symlink() else skill / "SKILL.md")
    paths.extend(home / filename for filename in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"))
    for path in paths:
        if path.is_symlink():
            target = path.resolve(strict=False)
            yield str(path) + " -> " + str(target) + ("" if target.exists() else " [broken]")
        elif path.is_file():
            yield str(path)


def search_roots(paths, hidden, content):
    """Keep the first spelling of an alias. Explicit hidden roots remain searchable."""
    roots = {}
    for value in paths:
        root = Path(value).expanduser().absolute()
        if not root.is_dir() and not (content and root.is_file()):
            raise ValueError(f"Search root does not exist or is not a directory: {root}")
        roots.setdefault(root.resolve(), root)
    for real, root in roots.items():
        for parent in real.parents:
            if parent in roots:
                parts = real.relative_to(parent).parts
                if hidden or not any(part.startswith(".") for part in parts):
                    break
        else:
            yield root


def search_many(args):
    started = time.perf_counter()
    roots = list(search_roots(args.path or ["."], args.hidden, args.content))
    results, engines, seen = [], [], set()
    for root in roots:
        remaining = args.max_results - len(results) if args.max_results else 0
        searcher = HighPerformanceSearch(
            base_path=str(root), name_pattern=args.name, extension=args.ext,
            content_pattern=args.content, case_sensitive=args.case_sensitive,
            is_regex=args.regex, file_type=args.type, include_hidden=args.hidden,
            no_ignore=args.no_ignore, max_results=remaining, forced_engine=args.engine)
        matches, stats = searcher.execute()
        engines.append(stats.engine)
        for match in matches:
            key = (os.path.normcase(os.path.normpath(match.path)), match.line_number)
            if key not in seen:
                seen.add(key)
                results.append(match)
        if args.max_results and len(results) >= args.max_results:
            break
    stats = SearchStats("+".join(dict.fromkeys(engines)),
                        round((time.perf_counter()-started)*1000, 2), len(results),
                        os.pathsep.join(map(str,roots)), args.name, args.ext, args.content)
    return results, stats


def metadata(results):
    grouped = {}
    for result in results:
        path = os.path.normpath(result.path)
        lines = grouped.setdefault(path, [])
        if result.line_number is not None:
            lines.append(result.line_number)
    for path, lines in sorted(grouped.items()):
        if lines:
            yield f"{path}:{min(lines)} ({len(lines)} matches)"
        else:
            yield path


def main():
    parser = argparse.ArgumentParser(
        description="⚡ Fast-Search: High performance file and text search engine using fd, ripgrep (rg), and threaded Python."
    )
    parser.add_argument(
        "-p", "--path", action="append", help="Root directory, repeatable (default: current directory)"
    )
    parser.add_argument(
        "-n", "--name", help="Search by literal name substring (or regex with -r)"
    )
    parser.add_argument(
        "-e", "--ext", help="Filter by file extension(s), e.g. 'py', 'ts,js', 'json'"
    )
    parser.add_argument(
        "-c", "--content", help="Search text content inside files"
    )
    parser.add_argument(
        "-t", "--type", choices=["file", "dir", "any"], default="any", help="Match type (file, dir, any)"
    )
    parser.add_argument(
        "-s", "--case-sensitive", action="store_true", help="Perform case-sensitive match (default: case-insensitive)"
    )
    parser.add_argument(
        "-r", "--regex", action="store_true", help="Treat name and content patterns as regular expressions"
    )
    parser.add_argument(
        "-H", "--hidden", action="store_true", help="Include hidden files and dotdirectories"
    )
    parser.add_argument(
        "-I", "--no-ignore", action="store_true", help="Do not respect .gitignore and ignore files"
    )
    parser.add_argument(
        "-m", "--max-results", type=int, default=50, help="Maximum number of results to return (default: 50)"
    )
    parser.add_argument(
        "--engine", choices=["auto", "fd", "ripgrep", "python"], default="auto", help="Force specific search engine"
    )
    parser.add_argument("--stats", action="store_true", help="Show search statistics on stderr")
    parser.add_argument(
        "--json", action="store_true", help="Output results as JSON"
    )
    parser.add_argument(
        "--quiet", "-q", action="store_true", help="Output only paths (one per line)"
    )

    parser.add_argument("--config", metavar="NAME", help="Inspect standard agent, skill and instruction locations")
    parser.add_argument("--metadata", action="store_true", help="Only paths, first line and hit counts")
    args = parser.parse_args()
    if args.max_results < 0:
        parser.error("--max-results must be zero or positive")
    if args.metadata and (args.json or args.quiet):
        parser.error("--metadata conflicts with --json and --quiet")
    try:
        if args.config is not None:
            if any((args.path,args.name,args.ext,args.content,args.json,args.regex,args.type!="any")):
                parser.error("--config is a standalone lookup")
            print("Standard locations only:")
            for line in config_paths(args.config, Path.home()):
                print(line)
            return
        results, stats = search_many(args)
    except (OSError, ValueError, re.error, RuntimeError) as exc:
        parser.exit(2, f"fast-search: {exc}\n")

    if args.stats:
        print(f"{stats.engine}: {len(results)} results in {stats.duration_ms:.2f} ms", file=sys.stderr)

    if args.json:
        payload = {
            "stats": asdict(stats),
            "limit_reached": bool(args.max_results and len(results) >= args.max_results),
            "results": [asdict(r) for r in results],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    if args.metadata:
        for line in metadata(results):
            print(line)
        if args.max_results and len(results) >= args.max_results:
            print("Limit reached; use -m 0 for all matches", file=sys.stderr)
        return
    for result in results:
        if args.quiet or result.line_number is None:
            print(result.path)
        else:
            excerpt = (result.line_content or "").strip()[:140]
            print(f"{result.path}:{result.line_number}:{excerpt}")
    if args.max_results and len(results) >= args.max_results:
        print(f"Result limit reached ({args.max_results})", file=sys.stderr)


if __name__ == "__main__":
    main()
