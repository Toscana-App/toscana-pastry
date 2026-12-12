# Pull request rules

What every pull request in this repository has to carry, taken from the open PRs of December 2026 (#106 to #123). `AGENTS.md` wins where they differ. Agents open PRs; only the user merges.

## Scope

- One PR per user story, with its backend and frontend changes together. A finding outside the story goes under "Visto de paso" in the body, not into the diff (the `GET /leads` 500 noted in PR #117).
- Docs, code and CI change together when one depends on the other (`security.md` §18 with the headers in PR #113; `api_endpoints.md` with the endpoint in PR #115).

## Stacked branches and shared files

- When a branch starts from another unmerged PR, say so at the top of the body and give the merge order (`#110 → #121 → #123`). The diff against `main` includes the base PR's commits until it merges (PRs #117, #118, #121, #123).
- Name the files you share with other open PRs and the conflicts to expect (PRs #115, #120, #122).
- Do not add a file that another open PR already adds. When a story's ODD (`odd/tasks/<story>.md`) lives in an open backlog PR, write the Log entry in your PR body and append it to the ODD once that PR is in `main` (PRs #114 and #115). Adding the same file in two PRs gives an add/add conflict (#116, #117, #118, #121, #122 and #123 against #112).

## Body

Write the title and body in Spanish, as the rest of the repository's PRs; code, comments and docstrings stay in English (`AGENTS.md`). The body says:

1. **Antes / Después:** what a user or operator sees, without code.
2. **Qué cambia:** each task (`T1`, `T2`, ...) with the files it touches.
3. **Cómo se probó:** the tests that failed before the change and pass after, the full commands and their counts (`uv run pytest -q`, e2e, `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`). A new CI check is shown red once against the old code (PRs #113 and #122).
4. **Decisiones a confirmar:** every choice taken on the user's behalf, with its question id (`P2`, `P8`) and the recommendation it followed. Never present those as decided. A pending ADR stays "Propuesta" until the user answers.
5. **Pendiente:** what waits on another decision or PR (`T9` waits on D1).
6. **Checklist de despliegue:** every manual step for production, in order, with the exact commands (key rotation and session revocation in PR #116, the role password in PR #118).

## Tests that fail for other reasons

Name a flaky or pre-existing failure and show it also fails on `main`; do not retry until green and report a clean run. When you fix one, say so in the body so other PRs know why they failed (PR #119 fixed `test_concurrent_uploads_only_one_wins`).
