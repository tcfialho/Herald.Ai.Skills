# git-commit — push UX

After successful execute, keep the session until push/no-push resolves. Push only through `commit_tool.py push`, only after explicit approval, never retry automatically.

## Destination

- upstream → use it;
- no upstream + one remote → `<remote>/<branch>`, with `--set-upstream`;
- no upstream + multiple remotes → ask which returned remote;
- no remote → skip push.

The approval shortcut “commit and push” exists only for an unambiguous destination. Never invent names.

Command: `push --remote <r> --branch <b> [--set-upstream] --temp-dir <t>`.

## UI

With upstream:

```markdown
# 📦 git-commit

## Push?

`<branch>` → `<upstream>` · **<ahead> commits** ahead · behind **<behind>**
```

Omit unavailable counts. Ask: `Push these commits now?` → push / skip.

One remote, no upstream:

```markdown
# 📦 git-commit

## Push?

`<branch>` will be pushed to `<remote>/<branch>` (new upstream).
```

Multiple remotes: show `# 📦 git-commit` + `## Push?` + ``<branch>` has no upstream. Choose a remote.`; one option per returned remote + Skip.

Success: `## ✅ Pushed` + ``<branch>` → `<remote>/<branch>`` → cleanup.

Failure: `## ❌ Push failed`, destination, verbatim `git_stderr` code block → cleanup; no retry.

Skip: `## ⚠️ Push skipped` + `Commits stay local on <branch>.` → cleanup.
