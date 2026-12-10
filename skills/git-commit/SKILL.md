---
name: git-commit
description: Create git commits from the user's changes — semantic grouped commits with synchronized timestamps. Use whenever the user asks to commit, save or record changes ("commit my changes", "commit this", "faça o commit", "commita", "salva as alterações", "cria os commits"). scripts/commit_tool.py runs git deterministically; the user approves the commit plan once.
---

# 📦 git-commit

**MUST: every chat message starts with this exact `# 📦 git-commit` H1 banner.**

The agent owns semantics and UI. `scripts/commit_tool.py` owns all Git mutation, immutable snapshots, plan persistence, atomic writes, session integrity and cleanup safety. Never bypass it.

There is exactly **one mandatory approval gate** before commit creation; a [pre-authorized commit](#pre-authorized-commit) is the only case where it was already satisfied. Extra interaction is allowed only for a user-requested adjustment, missing Git identity/branch input, or ambiguous push destination.

## Interaction

- No tool-call narration or preamble. Output only the current user-visible screen, beginning with the banner.
- `plan-update`/`validate` retries are silent; surface only after 3 failures.
- If `total_staged` reaches the configured threshold, one mid-flow line is allowed: `Analyzing <N> files staged…`.

<!-- skill-config:start -->
## Configuration

- Commit language: `en`
- Types: `feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert`
- Max description: `72`
- Synchronized timestamp: `true`
- Slow-analysis threshold: `30`
<!-- skill-config:end -->

## Normal flow

`prepare → [plan-update] → validate → show plan → user approval → approve → execute → [push] → cleanup`

1. Run `prepare`. Default staging remains **`git add -A`**; when the user limited the scope to specific files, use `prepare --only <file>` (repeatable, files only) instead. Reuse its exact `temp_dir`; never invent one.
2. Reword placeholders with `plan-update --message 'ID=message'`. For split/merge/regroup/reassign use `plan-update --plan-json '<complete plan>'`. **Never edit `commit-plan.json` directly.**
3. Run `validate`. Show only a validated plan.
4. Render the **complete validated plan + approval menu in one normal chat message**, then stop and wait. Never replace the plan with a question/menu.
5. After explicit approval in a later user turn: `approve --temp-dir <t>` then, only on success, `execute --temp-dir <t> --confirm --yes-plan`.
6. Render the commit report. Handle push via `references/push-ux.md`.
7. On push success/skip/failure, no remote, cancellation, or final reported commit failure: `cleanup --temp-dir <t>`.

## Pre-authorized commit

The gate is already satisfied only when **all** hold:
- the user explicitly told you to **commit**, and either named the files or said yes to an agent message that proposed committing a specific, already described set of files (asking to edit or review a file is not enough);
- the validated plan contains exactly those files, in one group (merge groups with `plan-update` if needed).

Then: `prepare --only <file>` (repeat per file) → `plan-update` → `validate` → `approve` → `execute` → report → `cleanup`, with no second question. The report must also list the committed files and any changes left out. A generic "commit my changes" is **not** pre-authorization. Any doubt or extra file → normal flow with the menu. If `--only` fails, never fall back to `git add -A`: show the error and ask which files to commit. Push still needs its own approval.

Options 3–6 → `references/adjust-flows.md`. Manual/diff-assisted planning → `references/legacy-path.md`.

The tool enforces `prepared → approved → executed → pushed`, immutable approved content, stale detection, rollback and safe cleanup. Error handling → `references/error-recovery.md`; implementation/debug details → `references/internals.md`.

## Tool output contract

Results are compact by default to save context. Use `--verbose-result` **only for diagnosis**.

Normal `prepare` returns only what the agent needs: `temp_dir`, state, branch/author/remote, `plan`, `staged_files`, file count and diff summary. Internal paths/hashes remain in the managed session.

- `status:"clean"`: stop; nothing to commit.
- `author:null`: show the Git-author warning and wait for name + email.
- `prepare`: returns plan.
- `plan-update`: returns updated plan.
- `validate`: returns only status/count/state; **reuse the last plan already in context**.
- `approve`: returns status/state/count.
- `execute`: returns report fields + push destination data.
- `push`/`cleanup`: return minimal outcome fields.

Copy filenames only from tool-returned `plan`/`staged_files`; parsing is NUL-safe. `--max-files 0` is the normal default; request positive diff files only when semantic tuning actually needs them.

## Plan rules

```json
{"version":1,"groups":[{"id":1,"message":"feat: add user profile caching","files":["src/cache/profileCache.js"]}]}
```

- Every staged change appears in exactly one group; no empty groups; groups ≤ staged files.
- Deletions must be assigned. For rename/copy, use the returned new `path`; the tool expands commit paths.
- Prefer commits by semantic concern.
- Message: `^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)!?: .{1,72}$`; one line, no scope.
- Fix invalid plans via `plan-update`, maximum 3 attempts.

## Approval menu

Prompt: `How do you want to proceed with this commit plan?`

| # | Option | Action |
|---|---|---|
| 1 | Approve and execute (commit only) | approve → execute; optional push prompt |
| 2 | Approve, commit and push | approve → execute → push to an **unambiguous** destination |
| 3 | Adjust messages or grouping | `references/adjust-flows.md` |
| 4 | Change author (name and email) | `references/adjust-flows.md` |
| 5 | Create new branch before commit | `references/adjust-flows.md` |
| 6 | Update `.gitignore` and unstage matching files | `references/adjust-flows.md` |
| 7 | Cancel | cleanup + stop |

Show option 2 only with a configured upstream or exactly one remote. Never push without explicit approval.

### Plan-display gate

For commit approval, use a normal chat message: **complete validated plan first, numbered approval menu immediately after it, then wait for the user**. Do not use structured `AskQuestion` for this gate.

The approval menu is invalid unless that same message contains every group and every file in the validated plan. A prior-turn plan, tool output, summary, counts, or “plan ready” does **not** count. Never truncate/collapse the plan because it is long. After options 3–6, render the complete refreshed plan again before approval.

For later push/`.gitignore` menus, append the numbered menu to the same uninterrupted chat message as its report/screen.

## Plan UI

```markdown
# 📦 git-commit

## Commit plan

Author: `<author.name>` `<<author.email>>`
Branch: `<branch>`

---

### Group N of M

> `<commit message>`

| Status | File |
|:------:|------|
|   A    | `path/to/file` |

`+X / −Y lines`
```

No remote: append

```markdown
---

> ⚠️ This repository has no remote configured — the push step will be skipped after commit.
```

## Commit report UI

```markdown
# 📦 git-commit

## ✅ Commits created

| # | SHA | Message |
|:-:|-----|---------|
| 1 | `a1b2c3d` | feat: add user profile caching |

**N commits** · **F files** · **+X / −Y** · `<synchronized_timestamp>`
```

Commit failure:

````markdown
# 📦 git-commit

## ❌ Commit <i> of <n> failed

```
<git_stderr>
```

Rollback done: <k> commit(s) reverted, staging preserved.
````

After rendering a final failure, cleanup.

## Style

- Emojis only: `📦` banner; `✅`/`❌`/`⚠️` status/warnings.
- File statuses: `A/M/D/R/C/T`.
- Tables for files/commits; blockquotes for commit messages; backticks for paths/SHAs/commands.
- Never show diff bodies or an unvalidated plan.

## Hard rules

- Invoke this skill's `scripts/commit_tool.py` by **absolute path**, with the user's repository root as CWD; never change CWD mid-flow.
- All Git mutations through `scripts/commit_tool.py`; never `--no-verify`.
- Keep default staging: `prepare` uses `git add -A`; `--only` is for user-limited scope, `--no-add` is only an explicit compatibility escape hatch.
- Never edit managed plan/session/manifest/snapshot files directly.
- Never ask for commit approval without rendering the **complete validated plan + numbered menu in the same message**; never `approve`/`execute` until the user answers that displayed plan, except in a pre-authorized commit.
- Never execute without successful `approve` for that session.
- `STALE_*` / `SNAPSHOT_*` are hard stops; follow `references/error-recovery.md`.
- Never invent branch/remote names or push without explicit approval.
- Never mention AI, Cursor, Antigravity, or `Co-authored-by` in commit messages.
