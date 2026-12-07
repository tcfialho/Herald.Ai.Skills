# git-commit — internals/debug reference

Read only when diagnosing tool/session behavior. Normal flows do not need these details.

## Snapshot/session guarantees

`prepare` records prepared HEAD, index tree, immutable private `snapshot.index`, manifest v2, plan SHA-256 and managed session sentinel. Execute builds commits from that frozen index, so later working-tree edits stay local and cannot alter approved content.

Freshness checks reject changed HEAD/index/plan. Each generated commit tree is compared with the expected frozen tree; mismatch triggers batch rollback.

Managed JSON files and snapshot copies use atomic replace/write semantics.

## Cleanup safety

Cleanup deletes only a verified direct child of the OS temp directory whose name starts `git-commit-` and whose session sentinel matches the repository + exact temp path. Otherwise it returns `UNMANAGED_TEMP_DIR`. Missing session directory is a no-op.

## Debug output

Default stdout is deliberately compact. Add `--verbose-result` to a command only when internal paths, hashes or diagnostic fields are needed. `COMMIT_TOOL_VERBOSE=1` enables informational JSONL events on stderr.

## Exit codes

`0` success; `10` not repo; `11` Git operation in progress; `12` clean; `20` invalid plan; `21` stale snapshot/plan; `22` invalid state; `23` unmanaged/untrusted session; `24` snapshot error; `30` commit failed; `31` rollback failed; `40` hook blocked; `50` push failed; `60/61/62` branch errors.

## Gotchas

- synchronized timestamps have 1-second resolution;
- hooks run against a temporary group index; staged-content changes by hooks are rejected via tree verification;
- signed commits may require local GPG interaction; signing is not disabled;
- after successful execute, the real index is reset to new HEAD while later working-tree edits remain uncommitted.
