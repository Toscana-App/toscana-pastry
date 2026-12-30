# Brief — ready-probe (backend only, 1 task = 1 PR)

Goal: add a public readiness probe `GET /ready` that checks DB connectivity and returns
503 when the DB is down, distinguishing "process alive" (`GET /health`) from "ready to
serve". No migration, no new dependencies, no frontend.

## Context (audited, do not re-derive)

- Baseline: `origin/main` @ `f3557bce` (2026-12-30). Branch: `feature/ready-probe` from
  `origin/main`, in a fresh worktree. Open a draft PR from the first commit.
- ODD: `/root/projects/toscana-pastry/odd/tasks/ready-probe.md` — read it first. The ODD
  and this brief are untracked in the main checkout and NOT in `origin/main`: copy both
  into your worktree branch and commit them as T0.
- `backend/src/main.py:218-220`: `health()` returns `{"status": "healthy"}` with no
  dependency access, mounted on the app root (`GET /health`), NOT under the `/api/v1`
  prefix used by routers (`main.py:125+`). Keep it exactly as is.
- `backend/src/main.py:55-59` already imports the shared `engine` from `data.db`.
  `data/db.py:46-68` bounds every statement with `statement_timeout`
  (`DB_STATEMENT_TIMEOUT_MS`) — a probe on that engine inherits a time bound.
- `docs/specs/api_endpoints.md:85-86` defines readiness (`{"status":"ready","db":true}`,
  200/503, no auth); `docs/specs/security.md:67` allowlists `GET /health` and `GET /ready`
  (root form). No consumer of `/ready` exists in the repo.
- `backend/tests/integration/api/test_public_routes_allowlist.py:19-42`: `PUBLIC_ROUTES`
  has `("GET", "/health")` and no `/ready`. The test requires every non-listed route to
  answer 401 without a session and every listed route to exist in the OpenAPI schema.

## Decisions (approved — do not reopen)

1. Mount `GET /ready` on the app root, next to `health` (consistent with the real
   `health` and `security.md`, not with the `api_endpoints.md` table's `/api/v1` prefix).
   Public, no authentication.
2. Pure connectivity probe on the shared `engine` (e.g. `SELECT 1` via `engine.connect()`).
   No request-scoped session (`get_db`), no application rows, no business decision.
3. Responses: DB up → `200 {"status":"ready","db":true}`. Any probe failure → `503
   {"status":"not_ready","db":false}`, generic body — no exception text or connection
   details to the client (details only in logs). Never 500, never a hung request.
4. Register `("GET", "/ready")` explicitly in `PUBLIC_ROUTES`.

## Work order (T1 → T2, single PR)

- **T1 — Handler.** Add `ready()` next to `health()` in `backend/src/main.py` using the
  already-imported `engine`. Catch broad exceptions from the probe and map them to 503.
- **T2 — Tests and allowlist.** New `backend/tests/integration/api/test_ready_api.py`:
  200 with the real test engine; 503 (bounded, generic body, no leaked error text) with
  an invalid engine / monkeypatched engine — do NOT stop Postgres. Add `("GET", "/ready")`
  to `PUBLIC_ROUTES`. Run the backend suite green.

## Acceptance criteria

1. `GET /ready` without credentials returns `200 {"status":"ready","db":true}` with the
   DB reachable.
2. With the DB unreachable, it returns `503` with `db: false` in bounded time, without
   leaking exception text or connection details.
3. `GET /health` unchanged (200, no DB access).
4. `test_public_routes_allowlist.py` includes the new route and passes; all other routes
   still answer 401 unauthenticated.
5. The probe takes no business decision and reads no application data; no migration, no
   new dependency.

## Do not

- Do not change `/health`'s route or semantics, add readiness for other dependencies
  (PDF, ARCA, Resend), wire Docker healthchecks, or touch the frontend.
- Do not edit `kanvas.json` or use `get_db` / request-scoped sessions in the probe.
