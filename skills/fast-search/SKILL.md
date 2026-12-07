---
name: fast-search
description: Find local files, directories, extensions, or text in files on Windows and Linux. Use for targeted filesystem and repository searches.
---

# Fast Search

Start at the smallest likely root. Expand only if needed. Honor ignore rules and
skip hidden files by default. Include hidden or ignored paths when relevant.

- Names or extensions: use `fd` (`fdfind` if installed under that name).
  For example, `fd -i -F --max-results 10 -- NAME ROOT`.
- Contents: use `rg -n -F -S -- TEXT ROOT` for literal text. Add `-g "*.py"`
  for an extension, `-l` for matching paths, or `-q` for existence only.
  Use regex only when the query calls for it. `rg -m` caps matches per file.
- Combined name, extension and content filters, a global cap, or JSON: use
  [scripts/search.py](scripts/search.py), resolved from this skill's directory.
  Use `python3` on Linux or `py -3` / `python` on Windows.
  Example arguments: `-p ROOT -n config -e py -c TEXT -m 10`.
  Add `--quiet` for paths or `--json` for machine-readable results.

Return only useful paths and line references. Report tool errors and distinguish
a capped search from a complete result. Check the active shell's quoting rules
for paths and patterns.
