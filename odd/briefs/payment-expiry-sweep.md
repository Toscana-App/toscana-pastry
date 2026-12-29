# Brief — payment-expiry-sweep (backend only, 1 task = 1 PR)

Goal: expire portal orders with a pending Mercado Pago payment after 24 h even when the
customer never returns, releasing the coupon use and cleaning the admin queue. The expiry
rule stays in the domain; the sweep only triggers it. No new dependencies. No frontend.

## Context (audited, do not re-derive)

- Baseline: `origin/main` @ `46696c02` (2026-12-27). Branch: `feature/payment-expiry-sweep`
  from `origin/main`. Open a draft PR from the first commit.
- ODD: `/root/projects/toscana-pastry/odd/tasks/payment-expiry-sweep.md` — read it first.
  It supersedes US-MAIL-01 T13/PM1; do NOT open or edit US-MAIL-01.
- Expiry rule: `backend/src/domain/order.py:236` `is_payment_expired` (constant
  `PAYMENT_EXPIRY` = 24 h at l. 30). Requires `payment_method == MERCADOPAGO`,
  `status == NEW`, unpaid, `payment_status == PENDING`, `now - created_at >= 24 h`.
- Today the only caller is `_expire_if_due` at `backend/src/api/v1/orders/router.py:240-245`,
  invoked only from `POST /orders/{id}/payment` (l. 259) and `GET /orders/{id}/payment` (l. 333).
- Application: `SQLOrderRepository.expire_pending_payment`
  (`backend/src/data/repositories/sql_order_repository.py:424-457`): guarded UPDATE
  (`status NEW`, `paid_at IS NULL`, `payment_status PENDING`) → `cancelled`/`FAILED`;
  only when `rowcount == 1` does it decrement `coupons.uses` (guarded `uses > 0`).
  Keep this method as the application primitive — do not encode time or expiry logic in it.
- Coupon is claimed at order creation (`router.py:578`, `claim_use`).
- Lifespan: `backend/src/main.py:67-80` (validates config, inits schema, `yield`, closes PDF client).
- RLS: `backend/migrations/0018_rls_role_policies.sql` sets `app.current_role` to
  `admin`/`customer`/`negocio` only; a process without a user sees no rows.
  `backend/src/data/db.py:132-134` resets the GUCs. There is no `'system'` policy yet.
- Migrations in main go up to `0032`. `0033` is reserved in docs by US-BAJA-01 and
  US-MAIL-01 provisionally uses `0038`: pick the next free number from `main` at
  implementation time and check open PRs for collisions. Migrations are immutable,
  plain SQL, `NNNN_name.sql`; the portable `upgrade` section must run on both SQLite and Postgres.
- Config: `backend/src/core/config.py`, `Settings` class at l. 107. `ENVIRONMENT` defaults to `prod`.

## Decisions (approved by the project owner — do not reopen)

1. Trigger: a task in the `lifespan` (no internal protected endpoint, no external trigger).
   One fresh session per run; set `app.current_role = 'system'`; interval default 300 s;
   config switch, OFF in tests by default; log how many orders expired per run.
2. DDD: repository exposes a candidate-read primitive filtered by state only
   (`new` + `PENDING` + unpaid) — **no 24 h filter in SQL**. The domain decides via
   `is_payment_expired`. Application keeps the optimistic guard (`rowcount == 1`), so a
   second run or a simultaneous customer return expires once and releases the coupon once.
3. One shared use case for expiry used by both `_expire_if_due` (customer return) and the
   sweep. No duplicated expiry logic in the loop.
4. If US-MAIL-01 is merged into main before this lands, the shared use case must write the
   outbox row for the expiry (same path as its T4). If it is not merged, do not add any
   outbox dependency — verify criterion 1 without it.

## Work order (T1 → T4, single PR)

- **T1 — Shared use case.** New `backend/src/domain/use_cases/expire_pending_payment.py`
  (follow the pattern of `backend/src/domain/use_cases/confirm_receipt.py` /
  `apply_payment_event.py`). `_expire_if_due` delegates to it. Unit tests: domain decides,
  repo primitive only applies.
- **T2 — RLS system policy.** New migration adding a `app.current_role = 'system'`
  policy on `orders` (read + expiry transition). Postgres RLS test as `toscana_app`
  following `test_rls_policies.py`; migration test following the `test_migration_NNNN.py` pattern.
- **T3 — Candidates + sweep.** Candidate-read primitive in `sql_order_repository.py`;
  new `backend/src/data/payment_expiry_sweep.py` (loop, own session, system context,
  per-run count log). Integration tests: >24 h `new`/`PENDING` → `cancelled`/`FAILED` and
  `uses - 1`; <24 h, paid, confirmed, cancelled untouched; second run is a no-op.
  Grep proof: no 24 h / time filter in the candidate query.
- **T4 — Lifespan + config.** Start/stop the task in `main.py` lifespan from the new
  config switch + interval. Integration test: switch off → no task; forced run with
  switch on → expiry. Full backend suite + e2e green.

## Acceptance criteria

1. A `new`/`PENDING` order > 24 h with no customer call ends `cancelled`/`FAILED` and the
   coupon use is released.
2. Orders < 24 h, paid, confirmed or cancelled are untouched.
3. Two runs (or sweep + customer return) expire once: `uses` decreases exactly once.
4. If US-MAIL-01 is merged, the sweep emits the same expiry-cancellation notice as the
   customer return; otherwise criterion 1 is verified without outbox.
5. Switch off → no execution; backend suite and e2e green.

## Do not

- Do not change the 24 h deadline, mail notifications, or other entities' expiries.
- Do not put business logic in SQL/WHERE/UPDATE or transactions (repo = persistence primitives only).
- Do not add dependencies, an endpoint, or a scheduler library.
- Do not edit `kanvas.json` (it has uncommitted work from another front) or `odd/tasks/us-mail-01-avisos-de-estado.md`.
- Do not run `git checkout` on the dirty tree; work in a fresh worktree off `origin/main`.
