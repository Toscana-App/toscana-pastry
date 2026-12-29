# Brief — lint-guardrails (frontend only, 1 task = 1 PR)

Goal: harden the frontend ESLint config (Vite + TanStack Router + Chakra UI v3) with
the `outtrue` plugin plus project-owned rules, and fix every finding in the same PR.
Design untouched: `DESIGN.md` wins.

## Context (audited, do not re-derive)

- Baseline: `origin/main` @ `c77da524` (2026-12-29, PR #241). Branch:
  `chore/lint-guardrails`, worktree `.worktrees/lint-guardrails` (already cut from
  `origin/main`). Open a draft PR from the first implementation commit. This brief and
  the ODD are committed on the same branch by scrum-master (T0); do not re-create them.
  Do NOT push this T0 commit separately — you open the single PR.
- ODD: `odd/tasks/lint-guardrails.md` — read it first.
- `frontend/eslint.config.mjs` today: `typescript-eslint` + `eslint-plugin-react-hooks`
  only; `react-hooks/set-state-in-effect` is `error`. No `outtrue`, no
  `no-restricted-syntax`. `frontend/package.json` has no `outtrue` (baseline 0 findings).
- Internal navigation already uses `Link as NextLink` from `@/router/navigation`
  (TanStack Router compat layer; e.g. `frontend/src/components/layout/Navbar.tsx:5`).
  Plain `<a href="/...">` is a full page reload. There is NO `window.location` in
  `frontend/src` (verified by search on the worktree); the own rule must still cover it.
- Pre-measured baseline (reported by Gaspar, re-confirm before editing):
  14 `outtrue/link-for-navigation`, 1 `outtrue/no-redundant-aria-label` (`Navbar.tsx`),
  8 full reloads (2 each in `LoginForm.tsx:498,502`, `PasswordRecoveryForm.tsx:69,127`,
  `PasswordResetForm.tsx:118,195`, `RegistrationForm.tsx`), 3 `title` as help text
  (`InvoiceDetail.tsx:533`, `OrderDetailPage.tsx:519`, `OrdersPage.tsx:173`),
  2 unlabelled fields (`DocumentDetail.tsx:360` QR URL Input, `TagsInput.tsx:55` draft Input).
- `outtrue` config reference: its README and
  `https://www.fluidfunctionalism.com/r/guardrails.json` (the `outtrueRules` list in
  `checks.mjs`, `layoutOnly` options in `plugin.mjs`). Decide whether `layoutOnly`
  (e.g. `layoutOnly-classname`) adds anything; if not, do not enable it.

## Decisions (approved — do not reopen)

1. `outtrue` `^1.1` is the ONLY new dependency, as a `devDependency` in
   `frontend/package.json` (+ lockfile). No other deps.
2. Enable the generic `outtrue` rules from `guardrails.json`; `layoutOnly` only with
   evidence it catches something real (see ODD D1). New own rules are `error`, not
   `warn`: `no-restricted-syntax` against `<a href="/...">` internal links and
   `window.location` (full reload), and against `title` used as help text.
3. Fix every baseline finding in this PR (T2). No `eslint-disable` blanket comments;
   scope a selector instead of lowering severity when a legitimate case appears
   (external links, `mailto:`).
4. `title` help text → visible help with accessible association (`aria-describedby`)
   or a label; `title` stays only for real tooltips. No design copy changes unless
   accessibility association requires it.

## Work order (T1 → T3, single PR)

- **T1 — Config.** Add `outtrue@^1.1` (devDependency only). In
  `frontend/eslint.config.mjs` register the `outtrue` plugin with its generic rules
  and add the own `no-restricted-syntax` rules above. Gate: `npx eslint src` must now
  report the baseline findings (not 0).
- **T2 — Fix findings.** All 14 `link-for-navigation`, the redundant `aria-label` in
  `Navbar.tsx`, the 8 `<a href>` reloads (migrate to `Link` from
  `@/router/navigation`), the 3 `title` help texts, and labels for the 2 unlabelled
  inputs. Gate: `npx eslint src` with 0 errors.
- **T3 — Elyx + final gate.** If any touched file is a source in
  `odd/elyx/design/sync.json` (Navbar, LoginForm, PasswordRecoveryForm,
  PasswordResetForm, RegistrationForm are), update the matching `.elyx` and run
  `design_sync.py stamp` — never edit `syncedCommit` by hand. If a fix changes no
  design surface, state that in the PR. Final gate, in order, from `frontend/`:
  `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.

## Acceptance criteria

1. `frontend/package.json` gains only `outtrue@^1.1` as a devDependency.
2. `npx eslint src` reports 0 errors with the new config; no new `eslint-disable`
   blankets.
3. Internal navigation uses `Link`; no plain internal `<a href="/...">` and no
   `window.location` reloads in `frontend/src`.
4. No `title` used as help text; every form input has a label or `aria-label`.
5. `tsc --noEmit`, `npm test` and `npm run build` green; Elyx stamped if sync
   sources were touched.

## Do not

- Do not run the shadcn CLI, do not vendor `fluid-guardrails/`, do not install the
  Fluid skill, do not touch the design (`DESIGN.md` wins).
- Do not add dependencies other than `outtrue@^1.1` (devDependency).
- Do not edit `kanvas.json`.
- Do not change backend code.
