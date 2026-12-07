# git-commit — manual/diff-assisted planning

Use only when auto-grouping is wrong or messages need diff context.

`preflight → collect → plan-update → validate → show plan → approval → approve → execute → [push] → cleanup`

- `collect --max-files 0` for path-only planning; positive `--max-files` only when diff files are needed.
- Default remains `git add -A`; `--no-add` is an explicit escape hatch.
- `collect` creates a managed `prepared` session and returns `temp_dir` + staged context. Internal snapshot/manifest paths stay hidden in compact mode.
- Build plan JSON in memory from literal returned paths, then `plan-update --plan-json '<complete JSON>'`; never write the plan file.
- `validate` does not repeat the plan in compact mode; retain the last validated/updated plan in context.
- Approval: `approve`, then `execute --confirm --yes-plan` only on success.
- Stale/snapshot failures → `error-recovery.md`.
