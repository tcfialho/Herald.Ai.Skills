# git-commit — adjustment flows

All options return to the **complete validated plan + numbered approval menu in one normal chat message**, then wait. Never jump directly to approve/execute.

## 3 — Messages/grouping

- Reword: `plan-update --temp-dir <t> --message 'ID=message'`.
- Split/merge/regroup/reassign: build a complete replacement from the last plan + returned `staged_files`, then `plan-update --plan-json '<JSON>'`.
- Never edit the plan file directly.
- Retry invalid plan at most 3 times. Stale/snapshot errors → `error-recovery.md`.
- On success, use the updated plan returned by `plan-update`, then show approval again.

## 4 — Author

Ask for name + email once → `set-author --name <N> --email <E>` → re-display the same validated plan + approval menu.

Author config does not change the prepared HEAD/index snapshot.

## 5 — Branch

Ask branch name → `create-branch --name <N>` → on success re-display the same plan on the new branch + approval menu.

`INVALID_NAME`, `BRANCH_EXISTS`, `CHECKOUT_FAILED`: show reason and return to menu. Branch creation does not change the prepared HEAD OID/index tree; approval still rechecks freshness.

## 6 — `.gitignore`

1. Read `.gitignore`; infer candidates from staged `A` entries/project signals.
2. Show candidates → `Apply all` / `Apply selected patterns` / `Cancel`.
3. On apply: edit/create `.gitignore` with deduplicated patterns, then `unstage --path <p>...` for matching newly-added paths.
4. This intentionally makes the session stale: cleanup old session → fresh `prepare` → show refreshed plan + approval menu.

If the fresh prepare is clean, report nothing remains to commit.
