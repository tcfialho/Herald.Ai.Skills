# git-commit — error recovery

Treat `code` as machine-readable; do not infer recovery from prose when it exists.

| Code | Action |
|---|---|
| `INVALID_PLAN` | fix through `plan-update` → validate |
| `STALE_HEAD` / `STALE_INDEX` | cleanup → fresh prepare |
| `STALE_PLAN` | refuse execute; if user still wants current changes, cleanup → fresh prepare |
| `SNAPSHOT_MISSING` / `SNAPSHOT_INVALID` | cleanup → fresh prepare |
| `INVALID_STATE` | do not bypass the state machine; report/recover from the valid prior step |
| `UNMANAGED_TEMP_DIR` | never delete/use that directory |
| `SESSION_MISSING` / `SESSION_INVALID` | session is untrusted; fresh prepare if appropriate |
| `COMMIT_CONTENT_MISMATCH` | batch rollback is attempted; report failure + rollback result |
| `HOOK_BLOCKED` / `COMMIT_FAILED` | report verbatim stderr + rollback result; cleanup |
| `PUSH_FAILED` | report; never retry automatically; cleanup |

State transitions: `prepared → approved → executed → pushed`. `failed` is terminal diagnostic state for execute failure.
