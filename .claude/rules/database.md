---
paths:
  - "backend/src/data/**/*.py"
  - "backend/src/api/**/*.py"
  - "backend/src/domain/use_cases/**/*.py"
  - "backend/migrations/**/*.sql"
  - "backend/tests/integration/data/**/*.py"
---

# Database rules

Rules taken from the open pull requests of December 2026 (security backlog US-SEC-01..11 and PRs #106, #110), where the same mistakes showed up in several places. `AGENTS.md` wins where they differ; layer rules (SQL only in `data/`, ports in `domain/`) are in `AGENTS.md` and `.claude/rules/fastapi.md`.

## Sessions and transactions

| Don't | Do instead | Why |
|---|---|---|
| Build a repository from anything but the request session (`session = get_db()` without `Depends`, a new `AsyncSessionLocal()`) | `def get_<thing>_repository(db: AsyncSession = Depends(get_db))` | Only the request session gets the rollback and the RLS reset of `get_db`. `leads/dependencies.py` passed the generator itself (fixed in PR #117) |
| Split one business operation across several commits (create the order, commit, then link the budget, commit) | One repository method or use case that writes everything and commits once (`OrderRepository.create_full_from_budget`, PR #121) | A failure or a double click between commits leaves orphans |
| Rely on the session closing to discard a failed request | `get_db` rolls back on any exception and re-raises (PR #121); do not catch and swallow inside it | Partial writes must not survive a failed request |
| Spend a limited resource (coupon use, stock, a daily quota) before the rest of the request is validated | Validate and price first; claim the resource right before the insert, in the same transaction (`claim_use` in `create_order_portal`, PR #121) | A rejected order must not consume the coupon |

Whether to add a Unit of Work is still open (P8): ADR `docs/adr/0003-atomic-writes-without-unit-of-work.md` (PR #121) proposes targeted fixes instead. Do not introduce one on your own.

## Races (check, then act)

Two clicks, two tabs or two devices can run the same request at once. A read followed by a write is not safe on its own.

| Don't | Do instead | Why |
|---|---|---|
| `SELECT` the state, check it in Python, then `UPDATE` | A conditional `UPDATE ... WHERE <expected state> RETURNING` and act on whether a row came back (`ImportRepository.claim_status`, `UPDATE budgets SET order_id ... WHERE order_id IS NULL`, PRs #121 and #123). No row means the other request won: answer 409 with a Spanish `detail` | The database decides who wins, atomically |
| Trust a conditional `UPDATE` when the condition reads other tables (`NOT EXISTS` an active recipe) | Lock the rows the condition depends on first: `FOR UPDATE` on the row you change and `FOR SHARE` on the rows the other side writes (`soft_delete` of ingredients and `SQLProductRepository.create/update`, PR #123) | In READ COMMITTED the `NOT EXISTS` sees the snapshot from before a concurrent, still uncommitted insert |
| Enforce a count limit ("N per day") with `SELECT count(*)` and then `INSERT` | `pg_advisory_xact_lock(<NAMED_CONSTANT_KEY>)` before the `INSERT ... SELECT`, released by the commit (`WHATSAPP_DAILY_LIMIT_LOCK_KEY`, PR #123) | Concurrent requests serialize only on that limit |
| Keep a lock across slow work (an HTTP call, a PDF render) | Lock as late as possible and commit right after the write | Every query has a 15 s `statement_timeout` that also counts the wait for a lock (PR #110 and its review); a long lock turns into 503s for other users |

## SQL text and search

| Don't | Do instead | Why |
|---|---|---|
| Build SQL with f-strings or `text(f"...")` | SQLAlchemy expressions, `func.<name>(...)` and bound parameters (`text(":param")` with `bindparams`) | SQL injection; PR #123 replaced an f-string advisory lock with `func` |
| Put the user's search term straight into `ilike(f"%{q}%")` | `contains_pattern(term)` from `data/accent.py` with `escape="\\"`, after `term.strip()` (PR #106) | `%` and `_` are wildcards: searching `VERANO_10` also matched `VERANOX10`, and `%` matched everything |
| Paginate, count or facet in Python | In the query, and with the same visibility filter as the list it describes (non-admin roles count only `available` products, PR #115) | Counts must not reveal hidden rows |

## Migrations

There is no migration runner (see "Known traps" in `AGENTS.md`).

| Don't | Do instead | Why |
|---|---|---|
| Take the next migration number from your branch alone | Check `backend/migrations/` on `main` and the open PRs before taking a number | Parallel branches have collided before |
| Put a password or another secret in a migration | Create the role without a password; the deploy step sets it from a secret (`0027_restrict_app_role.sql`, PR #118) | Migrations live in git |
| Ship a migration that changes roles, policies or data without a test | `tests/integration/data/test_migration_NNNN.py` that applies the script to Postgres and checks the result (`test_migration_0027.py`) | The suite builds tables with `create_all`, so nothing else runs the SQL |
| Leave the manual steps of a migration or a security change to memory | A "Deploy checklist" in the PR body with each command, in order (PRs #116 and #118) | Production is updated by hand |

## Tests for concurrency and Postgres features

- Test races against Postgres in `tests/integration/data/` (or `tests/integration/api/`) with `asyncio.gather`; when the timing matters, force the interleaving with cursor hooks so the test is deterministic (`test_ingredient_deletion.py`, PR #123).
- Never assume which of two concurrent requests wins. Assert that exactly one succeeded and check the stored data against the winner (`test_concurrent_uploads_only_one_wins`, fixed in PR #119 after it failed at random on `main`).
- Advisory locks, `FOR SHARE`, RLS and `statement_timeout` exist only in Postgres. Prove those guarantees in Postgres tests, not in tests that run on SQLite.
