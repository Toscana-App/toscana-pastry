# Brief — calc-price-list-pagination (backend only, 1 task = 1 PR)

Goal: `GET /calc/products/price-list` paginated should enrich costs only for the returned
page, instead of loading and cost-computing the whole matching catalog. No migration, no
API/frontend change, no new dependencies.

## Context (audited, do not re-derive)

- Baseline: `origin/main` @ `0944a624` (2026-12-29). Branch: `feature/calc-price-list-pagination`
  from `origin/main`, in a fresh worktree. Open a draft PR from the first commit.
- ODD: `/root/projects/toscana-pastry/odd/tasks/calc-price-list-pagination.md` — read it first.
  The ODD and this brief are untracked in the main checkout and are NOT in `origin/main`:
  copy both into your worktree branch and commit them as T0.
- PR #234 (`fix(calc)`: escape `%`/`_` in calc searches) is open and touches the same file.
  Cut your branch after #234 merges, or rebase onto it. Do not absorb this work into #234.
- `backend/src/data/repositories/calc/sql_calc_product_repository.py:242-255`
  `list_price_list`: calls `_matched_rows` unconditionally, then slices in Python.
  `_matched_rows` (l. 283): no `limit`/`offset`, `_enrich` over all rows. `_enrich` /
  `_lines_for` already batch line queries — batching is fine, the cost is the full set.
- Pattern to reuse: the `sort == "name"` branch of `list()` (l. 211-229) — `count` +
  `select ... order_by(func.lower(CalcProductORM.name)).limit(page_size).offset((page-1)*page_size)`,
  enriching only the page.
- Callers: paginated endpoint `backend/src/api/v1/calc/router.py:1251-1262`
  (`page_size` default 50, `le=PAGINATION_MAX=100`); CSV export at l. 1295 passes
  `page_size=None` and is the only caller that legitimately wants everything.
- Price-list has no cost/price/margin sort — only `lower(name)` — so paginating before
  enriching is safe here. `list()` with `sort=cost|price|margin` and `dashboard_data()`
  legitimately need the full computed set: leave them untouched.

## Decisions (approved — do not reopen)

1. Paginated path (`page_size` not `None`): same `_filters(q, category_id, "active")` +
   `order_by(func.lower(CalcProductORM.name))` + `count` + `limit`/`offset`, enrich only
   the page with the existing batched `_enrich`. Extract a small shared helper only if it
   keeps the diff clearer than inlining; do not touch `_matched_rows` or the non-name
   branch of `list()`.
2. `page_size=None`: keep `_matched_rows` (full load) for the export.
3. Response shape, `total`, ordering, rounding and guards unchanged. No migration, no
   schema/API/frontend changes. Cost computation stays in the domain (`compute_costs`);
   no business logic in SQL.

## Work order (T1 → T2, single PR)

- **T1 — Paginated path in `list_price_list`.** As above, in
  `backend/src/data/repositories/calc/sql_calc_product_repository.py` only.
- **T2 — Tests and gate.** Extend `backend/tests/integration/api/test_calc_price_list_api.py`:
  paginated request with `total > page_size` (page 2+), assert items/total/order/rounding
  identical to baseline behavior, assert the product query uses `limit`/`offset` and that
  cost-line queries cover only the returned page's product ids (assert on the query, not
  timing), and that export still returns all active products. Run the calc test set green.

## Acceptance criteria

1. Paginated `GET /calc/products/price-list` returns identical items, total, order and
   rounding for representative filters (`q`, `category_id`), including page 2+.
2. After a paginated request the product query uses `limit`/`offset` and cost-line queries
   cover only the returned page's product ids.
3. CSV export (`page_size=None`) still returns all active products, unchanged.
4. Existing `test_calc_price_list_api.py` passes, plus the new paginated test.

## Do not

- Do not change `list()` sorts, `dashboard_data()`, `_matched_rows`, the router, or the frontend.
- Do not add dependencies, migrations, or business logic in SQL.
- Do not edit `kanvas.json`.
