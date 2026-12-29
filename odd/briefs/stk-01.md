# STK-01: Ola 1 T0, specs for purchases and stock count

Docs only. No code, no migrations, do not edit `kanvas.json`.

## Sources (read them, do not re-derive)
- `odd/tasks/ola1_nucleo_stock_costo.md`: S1-S4, section "T0", decisions D1-D10 (all approved by the owner).
- `odd/tasks/ola1_e2e_test_cases.md`: proposed routes, tables, columns and status codes; T0 fixes them.

## Branch
`docs/ola1-stock-costo-specs`, already checked out in this worktree. One task = one PR, opened as draft from the first commit.

## Scope
- `docs/specs/api_endpoints.md`: endpoints for S1-S4.
- `docs/specs/p02_ingredients.md`: purchases and stock count section.
- `docs/specs/master_plan.md`: Ola 1 entry.
- `odd/tasks/ola1_nucleo_stock_costo.md`: Log entry.

## What the specs must fix
Response shapes of every endpoint (list vs detail), status enums, line ids, supplier name in reads, Money as integer cents and Qty as string (`backend/src/api/v1/money.py`), pagination and errors as in `AGENTS.md`, columns for the next migrations (check `backend/migrations/` for the free numbers), `PATCH` semantics, `receive` response and `Idempotency-Key`, cause catalog (D3), uncounted lines, negative stock, suggestion formula, rounding, `suggested_until` and `window_days` limits (D4), blocking deletion of a supplier or ingredient with an open order (D10).

For BE-PO-18, BE-PO-19, BE-CS-12 and BE-CS-13 write the recommendation in the test cases. The owner has not approved these, nor any formula or limit you choose: list each under "Decisiones a confirmar" in the PR body.

## Gate
- `git diff origin/main --stat` shows only the files in Scope.
- Every case in the test cases file maps to a route and status code in the specs; fix nothing in the cases, report mismatches in the PR body.
- Repository-relative paths only. PR body follows `.claude/rules/pull-requests.md`.
- The pre-push hook fails on `components/cards.elyx` and `screens/login.elyx`, stale on main. The owner approved `--no-verify` for the earlier Ola 1 docs pushes and asked for an automatic process: use it only while this branch touches no frontend file, and say so in the PR body.
