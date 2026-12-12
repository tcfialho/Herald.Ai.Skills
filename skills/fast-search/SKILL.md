---
name: fast-search
description: Find local files, directories, extensions, agent configurations or text on Windows and Linux. Use for targeted filesystem and repository searches.
---

# Fast Search

Local searches only. Use `python3 ~/.agents/skills/fast-search/scripts/search.py` on Linux, or `py -3` / `python` with [scripts/search.py](scripts/search.py) relative to this skill on Windows. Do not read the implementation or run help for these documented cases.

- Agent or skill installation, global instructions and symlinks: first run `--config NAME` alone, substituting the exact agent or skill name. This checks standard locations for Codex, Claude and Antigravity together, including hidden roots. Report links and targets as shown. Expand only for missing items or nonstandard installations. Do not infer absence elsewhere.
- Other searches: choose the smallest likely roots. Use one invocation with repeated `-p ROOT` for independent locations. Avoid searching a parent and its descendants separately. Expand to broader roots only when needed. For exhaustive requests cover the whole requested scope.
- Start with `--metadata` for paths, first matching line and count per file. Combine `-n NAME` (substring), `-t dir` or `-t file`, `-e py,js`, `-c TEXT`. Matching is literal and case-insensitive by default. Use `-s` for case, `-r` for regex. Include hidden entries with `-H`, ignored ones with `-I` when relevant. Use an explicit ignored root alone if necessary.
- The existing default is 50 matches globally. A limit warning means incomplete. Narrow the query or use `-m 0` for all matches. Read relevant lines directly if context matters. Use `--json` instead of metadata for complete matched lines, or `-q` for paths.
- For a single known file use direct lookup or `rg -n -F -- TEXT FILE`. Quote shell arguments. Return absolute paths, useful line references and uncertainties. Report errors. Never treat a partial search as exhaustive.
