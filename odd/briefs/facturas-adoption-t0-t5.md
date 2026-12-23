# Brief — facturas adoption (AF-02): T0 docs + T1 arca-service + T2 core-api client + T5 AFRelay retirement

**Goal**: swap the ARCA transport layer in toscana-pastry from AFRelay (pinned
Python service, `f9869d8`) to a thin Node 22 service (`arca-service/`) that
drives the `facturas` SDK (LaPyme, npm, **pinned exactly v0.30.0**, ESM,
Apache-2.0). The public P13 contract stays UNTOUCHED: the 6 endpoints, domain,
DB, RBAC matrix, PDF rendering and frontend. **1 ODD delivery = 1 branch = 1
PR** (draft from the first commit, per-task checklist in the PR body).

**Repo**: `/root/projects/toscana-pastry` · branch `feature/arca-service` from
`origin/main` @ `315ef5d5` (2026-12-21) · worktree per branch (never share a
worktree). Conventional commits, one commit per task.

**Audited context — do NOT re-derive:**
- P13 is in main: `backend/src/domain/invoicing.py` (incl.
  `build_fe_cae_request` with `CondicionIVAReceptorId`, RG 5616),
  `backend/src/api/v1/invoicing/{router,schemas,dependencies}.py` (6 endpoints,
  `require_admin`), `backend/src/data/repositories/sql_invoice_repository.py`,
  migrations 0011/0023, `pdfgenerator` (`POST /render/invoice-arca`, QR RG
  4291/2018), `frontend/src/modules/invoicing/`.
- Current ARCA layer (the thing being replaced):
  `backend/src/data/invoicing/afrelay_client.py` — httpx.AsyncClient, Bearer
  static secret, 30 s timeout, retry ×2 on network errors only; ABC:
  `last_authorized(cuit, punto_venta, tipo_cbte) -> int`,
  `request_cae(cuit, request: dict) -> AfipCaeResult`,
  `consult(cuit, punto_venta, tipo_cbte, numero) -> AfipConsultResult`;
  factory `build_afip_client(settings)` in the same file; error mapping
  (connect/timeout → `AfipUnavailableError`, 401 →
  `AfipCredentialMissingError`, ARCA error → `AfipWsfeError` sanitized, no
  `details` propagation). Config: `AFRELAY_URL`/`AFRELAY_JWT_SECRET` in
  `backend/src/core/config.py` + `validate_startup` (prod requires both).
  Infra: `infra/afrelay/{Dockerfile,0001-env-flag.patch,README.md,certs/,xml/}`,
  compose service `afrelay` (127.0.0.1:8110).
- `arca-processor/` (Bun+Hono OCR ingestion) is a SEPARATE subsystem: do not
  touch, do not cross lines. Its docker-compose + loopback + Bearer pattern is
  the local reference for standalone service hygiene.
- LXC: Node v22.22.3, npm 10.9.8. (npm 10.9.8 has a known arborist crash on
  jsdom resolution — `arca-service` has no jsdom; if install misbehaves use
  `npx -y npm@latest install`.)
- `facturas` v0.30.0 (pre-1.0): env `ARCA_TAX_ID`, `ARCA_ENVIRONMENT`
  (test|production), `ARCA_CERTIFICATE_PEM`, `ARCA_PRIVATE_KEY_PEM`; CLI
  `npx facturas init` / `check`; `createArcaClient()`, low-level transports via
  `client.wsfe` (WSFEv1 calls), QR URL per authorized voucher, idempotency via
  store + `idempotencyKey`. **After install, the truth is
  `node_modules/facturas/dist/` types + `node_modules/facturas/docs/llms.txt`
  for the installed version** — code against those, not against this brief.
- CUIT emisor: **27399672975** (public voucher data; goes to `ARCA_TAX_ID`).

**Work order** (one commit per task; integrate shared files before committing):

### T0 — Docs
- `docs/specs/p13_invoicing.md`: update RNF-P13-02 (secrets now live in the
  arca-service local gitignored `.env`: `ARCA_CERTIFICATE_PEM` /
  `ARCA_PRIVATE_KEY_PEM` / `ARCA_TAX_ID`; no `AFRELAY_JWT_SECRET` in backend)
  and RNF-P13-03 (backend points at arca-service via `ARCA_SERVICE_URL` /
  `ARCA_SERVICE_TOKEN`; arca-service picks test/prod via `ARCA_ENVIRONMENT`,
  default test; prod validation at core-api startup). Minimal diff, keep the
  spec structure.
- `docs/specs/master_plan.md`: one line in the facturación phase: ARCA layer =
  `arca-service` (facturas SDK v0.30.0 pinned, replaces AFRelay).
- `AGENTS.md` (repo root, exists): add a short note: before using `facturas`,
  follow the `facturas` agent skill if installed and read
  `node_modules/facturas/docs/llms.txt`; the types in
  `node_modules/facturas/dist/` are the truth for the installed version.
- DoD: diff = only those 3 files.

### T1 — `arca-service/` (new top-level dir, Node >= 22, ESM)
- `package.json`: private, `type: module`, `engines.node >= 22`, dependency
  `facturas` pinned exactly `"0.30.0"` (pre-1.0: never a range), minimal
  runtime framework (keep deps minimal — plain `node:http` or Hono like
  arca-processor; your call, document it), devDeps `typescript` +
  `@types/node`. New files in snake_case (repo rule).
- Endpoints (loopback only; Bearer `ARCA_SERVICE_TOKEN` env, **fail-closed** —
  missing token in a non-dev mode ⇒ reject; `GET /health` exempt):
  - `POST /arca/last-authorized` `{cuit, punto_venta, tipo_cbte}` →
    `{last_authorized: int}`
  - `POST /arca/request-cae` `{cuit, fe_cae_req: <dict shape of
    build_fe_cae_request>}` → `{resultado: "A"|"R", cae?, cae_vto?,
    observaciones: []}`
  - `POST /arca/consult` `{cuit, punto_venta, tipo_cbte, numero}` →
    `{resultado, cae?, cae_vto?, observaciones: []}`
  - `GET /health` → `{ok: true}`
  Map these to the SDK's `client.wsfe` low-level calls (FECompUltimoAutorizado,
  FeCAESolicitar, FECompConsultar). On ARCA failure: JSON error, never leak
  paths/PEMs/tokens. Document the exact error shape in the service README —
  T2 is written against it in the same PR.
- Idempotency v1: no external store (core-api owns `unique(order_id)`); SDK
  in-memory WSAA cache is enough. Note it in the README.
- `docker-compose.yml` (repo root): replace the `afrelay` service with
  `arca-service` (Dockerfile `node:22-alpine` multi-stage, `npm ci`, bind
  **127.0.0.1:8120:8000** loopback only, `${ARCA_SERVICE_TOKEN:?}` fail-fast,
  `ARCA_ENVIRONMENT` default `test`, ARCA_* env passthrough). No public ports.
- `arca-service/.env.example`: `ARCA_TAX_ID=`, `ARCA_ENVIRONMENT=test`,
  `ARCA_CERTIFICATE_PEM=`, `ARCA_PRIVATE_KEY_PEM=`, `ARCA_SERVICE_TOKEN=`.
  `.gitignore`: `arca-service/.env`, `arca-service/node_modules`.
- Run on the LXC (no cert yet — this is the expected stopping point):
  1. `cd arca-service && npx facturas init --cuit 27399672975 --env test
     --no-paste` → capture the printed steps verbatim into the PR body (they
     tell the owner what to do in ARCA with his clave fiscal to obtain
     `arca-test.crt`).
  2. `npx facturas check` → capture which layer/step it reports and where it
     must be fixed in ARCA. Expected: missing certificate. Report exactly what
     it prints; do NOT force it further.
- `npx skills add LaPyme/facturas` (repo agent skills).
- Tests (vitest): endpoints with the wsfe client mocked (zero network),
  Bearer fail-closed, error mapping. Gates: `tsc --noEmit` + `vitest run`
  green.
- If a version-aging policy blocks installing `facturas` 0.30.0: STOP and ask
  the owner; do not change the policy.

### T2 — core-api client swap (same ABC)
- `backend/src/data/invoicing/afrelay_client.py` →
  `arca_service_client.py`: `ArcaServiceClient` over httpx against the
  arca-service endpoints (same ABC signatures, same error mapping as the file
  you replace — read it first; it is the template).
- Factory `build_afip_client(settings)`: with `ARCA_SERVICE_URL` →
  `ArcaServiceClient`; without config → client that raises
  `AfipUnavailableError` on call (no crash at startup; 503 degradation
  invariant, RNF-P13-05).
- `backend/src/core/config.py`: `AFRELAY_URL`/`AFRELAY_JWT_SECRET` →
  `ARCA_SERVICE_URL`/`ARCA_SERVICE_TOKEN`; `validate_startup`:
  `ENVIRONMENT=prod` requires both.
- `backend/.env.example`: swap the `AFRELAY_*` lines for `ARCA_SERVICE_*`.
- `backend/src/api/v1/invoicing/dependencies.py`: update imports only (DI
  signature unchanged).
- Tests: `tests/unit/data/test_afrelay_client.py` → `test_arca_service_client.py`
  (httpx.MockTransport, zero network); `tests/unit/domain/test_config_afrelay.py`
  → `test_config_arca_service.py`. The `FakeAfipClient` in
  `test_invoices_api.py` keeps working (ABC unchanged). RBAC matrix and PDF
  tests INVIABLE-to-touch: they must pass unchanged.
- Gate: `cd backend && PYTHONPATH=src .venv/bin/python -m pytest -q` — baseline
  on origin/main: 4 pre-existing failures in `test_order_window_api`
  (host TZ, UTC-3). Do not fix them in this PR.

### T5 — AFRelay retirement (only after T2 green)
- Delete `infra/afrelay/` entirely (Dockerfile, patch, README, `certs/`,
  `xml/`); the compose service was already replaced in T1.
- Zero references: `grep -rnE "AFRelay|afrelay|AFRELAY" backend/src
  backend/tests docker-compose.yml infra/` → empty;
  `grep -n "AFRELAY_" backend/.env.example` → empty.
- `odd/tasks/afrelay-migration.md`: header note `SUPERSEDED (transport layer)`
  — the RG 5616 work (`receptor_condicion_iva` in domain/DB) stays valid;
  pointer to `odd/tasks/facturas-adoption.md`.
- The reconciliation flow (AF-01 S4) in `issue_invoice` stays as-is: still
  correct against the new transport.

### T3/T4 — homologación onboarding + real smoke: DECLARED PENDING
Waiting for the owner's `arca-test.crt` (he requests it in ARCA with his clave
fiscal; T1's `init` output above lists the exact steps). When it lands: copy
the PEMs into `arca-service/.env` with a command, without ever printing them;
re-run `npx facturas check`; real issuance against homologación (Factura C,
receptor `doc_tipo=99`, `receptor_condicion_iva=5`, 14-digit CAE), PDF with QR
downloadable, retry → 409 idempotency, service down → 503. Evidence (CAE,
number, PV) in the PR — never PEMs/keys. Do not fabricate this part.

**PR**: `gh pr create --draft --base main --head feature/arca-service` as soon
as the first commit lands; checklist T0…T5 in the body with the REAL
verification state after every push (verify the body actually changed —
`gh pr view --json body`). Body: what and why per hunk, decisions D1–D8 from
the ODD, the init/check outputs, honest gate state (what ran where).

**Hard constraints**: no public contract / frontend / pdfgenerator /
arca-processor changes; never `ARCA_ENVIRONMENT=production`; never print or
commit private keys/PEMs; 1 ODD = 1 PR; if blocked by a version policy, stop
and ask.
