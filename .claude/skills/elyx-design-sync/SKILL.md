---
name: elyx-design-sync
description: Use when changing frontend/, theme.ts or DESIGN.md, or when the design_sync hook reports a stale design. Updates the mirrored Elyx design and stamps it with the code commit.
---

# Elyx design sync

`odd/elyx/design/` mirrors the frontend screen by screen (tokens, Chakra UI v3 components, screens). The design must always match the code: a frontend change that touches a design's sources ships with that design updated and stamped with the code commit it reflects.

## Model

- `odd/elyx/design/sync.json` is the source of truth: for each `.elyx`, its `sources` (repo-relative paths) and `commit` (full sha the design is synced to).
- Top-level layers of components and screens mirror that commit, shortened to 12 characters, in `meta.syncedCommit` (Elyx's Layer Data panel). Token files cannot carry `meta`; their commit lives only in `sync.json`.
- **Stale**: a commit after the recorded one touches a source. **Broken**: recorded commit unknown or outside the history, missing source, mirror that disagrees with `sync.json`, a `"frontend/..."` path cited in the design but absent from `sources`, or a `.elyx` missing from the manifest.
- Guard: `odd/elyx/tools/design_sync.py` (`check`, `stamp`). Hooks in `.githooks/`: `post-commit` warns, `pre-push` blocks the checked-out branch.

## Steps

1. Before editing code, run `python3 odd/elyx/tools/design_sync.py check`. Report stale designs unrelated to your task; do not cover them.
2. Commit the code change. The hash only exists after the commit, so the design goes in the next commit.
3. For each design that `check` (or the `post-commit` hook) reports, edit the `.elyx` so it matches the new code: copy, states, real Chakra props (from the component and the chakra-ui MCP), existing tokens. Never invent values. A change with no visual effect is still reviewed and stamped: the stamp means "reviewed against this commit".
4. `python3 odd/elyx/tools/design_sync.py stamp <design>` (path as listed in `sync.json`, or `--all`). Never write the hash by hand. If it warns about uncommitted changes in a source, commit them and stamp again.
5. `elyx normalize -w <file>`, then `elyx diagnostics odd/elyx/design` (0 errors), and `elyx render` the touched screen to check the result.
6. Commit the design on its own: `design(elyx): sync <design> to <hash12>`. Run `check` (exit 0) before pushing.

## New screen or component

Create the `.elyx` with `meta: {syncedCommit: "000000000000", ...}` on each top-level layer (`stamp` replaces it), add its entry to `sync.json` with every source (including each `"frontend/..."` path its `meta` cites), and stamp it. A new route file in `frontend/src/routes/` without a design is reported in the PR as pending design.

## Setup and checks

```bash
git config core.hooksPath .githooks               # once per clone
python3 odd/elyx/tools/design_sync.py check      # exit 1 when a design is stale or broken
python3 -m unittest discover -s odd/elyx/tools    # tests for the guard
```

Without the hooks active (new clone, worktree, cloud agent), run `check` before pushing. Emergency bypass: `git push --no-verify`; note it in the PR and sync the design in the next commit.

## Pitfalls

- `elyx normalize` drops comments before the `import` lines, so the stamp cannot live in a header comment.
- `meta` accepts only strings, numbers and booleans; that is why `sources` lives in `sync.json`.
- The repo merges into `main` with merge commits, so stamped hashes stay in `main`'s history. With squash or rebase merges, `check` would report "not in the checked history"; stamp again after the merge.
- `pre-push` checks only the checked-out branch; pushing another branch is reported, not checked.
