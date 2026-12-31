# Agent Guide

Toscana Pastry agent context and rules. Single source of truth for every agent: Pi reads this file directly, Claude Code imports it from `CLAUDE.md`.

## Project

Project: Toscana Pastry, the operating tool of one pastry shop (Toscana): admin back office plus a portal for resellers (`negocio`) and end customers (`cliente`).
Scope: single shop in v1. It is not a SaaS and multi-tenant is out of scope (`docs/PRD-toscana-pastry.md`, `PRODUCT.md`).
Architecture: Domain-Driven Design (DDD) with Hexagonal influence.
Tech Stack: Vite SPA with TanStack Router + React 19, Chakra UI v3, FastAPI, SQLAlchemy (Async), PostgreSQL 16. Rate limiting is an in-process sliding window (`backend/src/api/v1/rate_limit.py`); there is no Redis.
Philosophy: TDD, Clean Code, Security-first, Async-first.

### Repository layout

| Path | What lives there |
|---|---|
| `backend/src/domain/` | Business rules: frozen dataclasses and pure functions, no DB imports (e.g. `calc_material.py`, `pricing.py`) |
| `backend/src/data/` | ORM models (`models.py`) and SQL repositories (`repositories/`, `repositories/calc/`) |
| `backend/src/api/v1/<feature>/` | FastAPI `router.py`, Pydantic `schemas.py`, `dependencies.py`; money types in `api/v1/money.py` |
| `backend/src/core/` | Configuration (`config.py`) |
| `backend/migrations/` | Numbered SQL migrations (`NNNN_name.sql`) |
| `backend/tests/{unit,integration}/` | pytest suites; `backend/e2e/` is the API-level e2e runner |
| `frontend/src/routes/` | TanStack Router file-based routes; `src/routeTree.gen.ts` is generated (user-facing segments are Spanish: `pedidos`, `presupuestos`, `entrega`) |
| `frontend/src/modules/<feature>/` | Feature code: `service.ts`, `schema.ts`, `types.ts`, `components/`, `hooks/` |
| `frontend/src/lib/api.ts` | HTTP client (`API_BASE_URL`, `ApiError`, session refresh) |
| `pdfgenerator/` | PDF rendering package |
| `arca-service/` | Node service that issues ARCA invoices (WSFEv1); called only by the backend |
| `arca-processor/` | ARCA documents service (OCR, reconciliation; Bun, own compose), proxied by the backend |

## Sources of truth and workflow

- **Documentation map:** `docs/README.md`. Start there: it says what to read for each kind of task and links the guideline of each area (`docs/<area>/README.md`), the module map (`docs/features/README.md`) and the feature recipe (`docs/recipes/new_feature.md`).
- **Product:** `docs/PRD-toscana-pastry.md` and `PRODUCT.md` (users, roles, constraints). Screen specs: `docs/specs/pNN_*.md`; endpoints: `docs/specs/api_endpoints.md`; security: `docs/specs/security.md`; brand and UI tokens: `DESIGN.md` (root).
- **Architecture decisions:** `docs/adr/`.
- **Work plans (ODD):** `odd/tasks/<topic>.md`, one per body of work, with Specs, Tasks and a dated Log. Read the Log before resuming a task and append to it when you finish a step.
- **Task briefs:** `odd/briefs/<id>.md`, the self-contained order for one task: sources, scope by file, patterns to copy, prohibitions and the exact final gate. When a brief exists, follow it.
- **Evidence:** screenshots and recon notes in `odd/evidence/`.
- **UI design (Elyx):** `odd/elyx/design/` mirrors the frontend screen by screen (tokens, Chakra UI components, screens). `odd/elyx/design/sync.json` maps each `.elyx` to its code sources and the commit it is synced to. Kept in step with the code: see "Keep the Elyx design in sync".
- **Decisions:** `PREGUNTAS.md` logs questions to the user, the proposed decision and how each was closed. Check it before re-asking something.
- **Board:** `kanvas.json` tracks tasks by group (`state`, PR, notes). Change it with `python3 .agents/skills/kanvas/kanvas.py` (skill `kanvas`; Kanvas v0.5.0, vendored unmodified).

If these sources disagree with each other or with the code, do not pick one silently: ask the user (see "Resolve gaps before acting").

## Commands

Run from the repository root unless noted. These mirror `.github/workflows/ci.yml`.

```bash
# Database for local work and tests (needs POSTGRES_PASSWORD in the root .env, see .env.example)
docker compose up -d db

# Backend (Python 3.12, uv)
cd backend
uv sync --frozen
uv run pytest -q -n 4 --dist loadgroup  # full suite, what CI runs
uv run pytest -q                      # full suite in one process
uv run pytest -q tests/unit/domain    # domain unit tests only
uv run ruff check src/<file>.py       # lint the files you touch (not in CI yet, ADR 0008)
uv run ruff format --check .         # CI gate
./dev.sh                              # API on :8000 with ENVIRONMENT=dev (the API defaults to prod)

# Frontend (Node 22)
cd frontend
npm ci
npx eslint src
npx tsc --noEmit
npm test                              # vitest run
npm run build
npm run dev                           # http://localhost:3000

# API e2e suite (needs Postgres on 127.0.0.1:5432 and port 8100 free)
python backend/e2e/run.py

# Apply one SQL migration to the local database (once per script, in number order)
docker compose exec -T db psql -U postgres -d toscana_db -v ON_ERROR_STOP=1 < backend/migrations/NNNN_name.sql
```

Known traps:

- `.githooks/pre-commit` blocks a commit that leaves a backend file unformatted or adds Ruff violations to it. It needs `git config core.hooksPath .githooks` (once per clone) and `uv sync --frozen` in `backend/`.
- Integration tests need a running Postgres. `TEST_DATABASE_URL` defaults to `postgresql+asyncpg://postgres:password@localhost:5432/toscana_test`, and `backend/tests/pg_support.py` refuses any database whose name does not end in `_test`. Integration tests truncate every table before each test, so each `-n` worker uses its own database (`toscana_gw0_test`, ...). A test that creates or alters a role or a fixed-name database must carry `pytest.mark.xdist_group(CLUSTER_GROUP)` (`pg_support.py`), and `-n` always goes with `--dist loadgroup`.
- Older briefs write the gate as `python -m pytest -q`; CI uses `uv run pytest -q -n 4 --dist loadgroup`. Both run the same suite; prefer `uv run`.
- There is no migration runner and no table that records applied migrations. With `ENVIRONMENT=dev`, startup runs `init_db`, which calls `Base.metadata.create_all`: it creates missing tables but never alters existing ones. In `prod` the API creates nothing and refuses to start if a table is missing; a new database is built once with `backend/scripts/init_schema.py`. Apply each new SQL script to every existing database by hand, once (command above); RLS policies (`0018`, `0026`, `0034`) exist only in the scripts. Tests build tables with `Base.metadata.create_all`, not with the migrations. Migration numbers have collided between parallel branches: update from `main` and check `backend/migrations/` before taking the next number.
- A route file with children (`pedidos/$id.tsx` next to `pedidos/$id/editar.tsx`) is a layout: without `<Outlet />` it hides them. Put the page in `$id/index.tsx`; `src/router/routes.integration.test.tsx` checks it.
- On a pull request CI runs only the areas it touches (`.github/scripts/changed_areas.py`); a path without a rule runs everything, and so does every push to `main`. A new top-level folder with tests needs its area there and its job in `ci.yml`.
- CI also runs a Lighthouse job on `/` and `/contact` (performance 0.8; accessibility, best practices and SEO 0.9).

## Core rules

- **TDD Mandatory:** No implementation without a passing test.
- **Code Style:** Python (PEP8, type hints), TypeScript (strict mode, functional).
- **Security:** Strict adherence to `docs/specs/security.md`.
- **No secrets in the frontend:** API keys, tokens, passwords and any other credential live only in backend env vars. Vite inlines every `VITE_*` variable into the JavaScript the browser downloads, so `VITE_*` is only for non-secret values in the allow-list of `frontend/src/public-env.test.ts` (enforced in CI, together with the `secret-scan-build` gitleaks step). When the browser needs a service that requires a credential, call a backend endpoint that adds it (example: `/api/v1/admin/arca/*` adds `ARCA_API_TOKEN`). Never hard-code a key in frontend source, not even a made-up one; test files may use obviously fake values.
- **Naming:** English identifiers. Python files and dirs in snake_case; React component files in PascalCase (`ProductsCatalog.tsx`); other frontend files follow the existing names in their folder.
- **Exploration:** Explore the project with CodeGraph (`codegraph_explore`, or the `codegraph` CLI). Only when CodeGraph is not installed (no MCP tool and no `codegraph` CLI, as in cloud containers), search with `rg`.
- **Gaps:** When something is unclear, check the code and the conversation first. If still unclear, ask the user. Never invent requirements or make changes outside the requested specifications.

## Prohibitions and what to do instead

| Don't | Do instead | Why |
|---|---|---|
| Use `float` for money, quantities or percentages | `Money`, `Qty`, `Pct` from `backend/src/api/v1/money.py`; `Decimal` with `ROUND_HALF_UP` in domain math | Rounding errors in prices; the Money contract must not change (PRD) |
| Persist derived prices or the consumer markup on products | Derive prices on every read; the markup is a shop setting | `PRODUCT.md`: prices are never persisted |
| Compute prices in the frontend | Call `POST /api/v1/pricing/preview` (or `/pricing/preview/dual`) | No client-side pricing mirror |
| Accept computed fields from the client (costs, totals, line totals, `*_snapshot`) | Compute them on the server; Pydantic schemas with `extra="forbid"` | `security.md` §8 |
| Return end-consumer prices to `negocio` or reseller prices to `cliente` | Resolve the price list by role in the backend and test both roles | A cross-list leak is a critical failure, not cosmetic |
| Import the database layer from `domain` | Put SQL/ORM in `data` repositories behind domain interfaces | Layer rule below |
| Put an API key, token or secret in a `VITE_*` variable or in frontend code | Keep it in a backend env var and expose a backend endpoint that uses it; add a `VITE_*` name to the allow-list in `frontend/src/public-env.test.ts` only for public values | Every `VITE_*` value ships in the browser bundle (`security.md` §1) |
| Search with `grep`, `rg` or the Grep tool while CodeGraph is available | CodeGraph (`codegraph_explore` or the CLI); `rg` only when CodeGraph is not installed | Repository rule |
| Write absolute machine paths (`C:\...`, `E:\...`) in docs, briefs or agent files | Repository-relative paths | Other machines and cloud agents cannot resolve them |
| Change the frontend and leave its Elyx design behind, or edit `syncedCommit`/`sync.json` hashes by hand | Update the `.elyx` and run `design_sync.py stamp` | The design must always match the code it mirrors |

## Working rules

### Explore with CodeGraph

Explore the project through CodeGraph: the `codegraph_explore` MCP tool first, the `codegraph` CLI (`query`, `explore`, `callers`, `callees`, `impact`) when MCP is unavailable. Run `codegraph sync -q .` before CLI reads.
Guardrail: while CodeGraph is available, never search with `grep`, `rg`, or the Grep tool; open a known path with a file read and send every search through CodeGraph.
Fallback: when neither the MCP tool nor the `codegraph` CLI is installed (for example in a cloud container), search with `rg`. Do not install CodeGraph to get around this.

### Resolve gaps before acting

A request rarely carries every detail: part is in the message, part in the code, part still in the user's head. Fill each gap in this order:

1. **Code and conversation**: look for the answer in the codebase and in what was already discussed.
2. **Ask**: if the gap remains, ask the user one focused question and wait for the answer.
3. **Stay in scope**: change only what was requested. Keep requirements to what the user specified; a plausible assumption is still an assumption.

The more work is delegated, the more this boundary matters.

### Keep the Elyx design in sync

A change that touches a source listed in `odd/elyx/design/sync.json` ships with its `.elyx` updated and stamped with the code commit (`design_sync.py stamp`, never by hand). `pre-push` blocks stale designs; activate hooks once per clone with `git config core.hooksPath .githooks`. Procedure: skill `elyx-design-sync`.

## Code style

### General
- Use English for all code (variables, functions, classes), comments and docstrings, even where an older brief asks for Spanish docstrings. User-facing text (UI copy, API error messages) stays in Spanish.
- File naming: see "Naming" under Core rules.

### Python (Backend)
- Follow PEP8.
- **Strict Typing:** Use type hints for every function signature.
- **Async/Await:** All I/O operations (DB, API, File System) MUST be `async/await`.
- No magic numbers; use constants or configuration.

### TypeScript (Frontend)
- Use strict typing. Avoid `any`.
- Functional components with hooks.
- UI with Chakra UI v3 and the tokens in `DESIGN.md`. Tailwind is installed but barely used.

### Architecture enforcement
- Domain models MUST NOT depend on the database layer.
- Repositories in `data` layer handle SQL/ORM details.
- Services in `domain` handle business rules.

## API conventions

### General
- **Protocol:** RESTful.
- **Version:** `/api/v1/...`
- **Format:** `application/json`.
- **Error Handling:** `HTTPException` with the right status code and a `detail` string in Spanish; the frontend (`lib/api.ts`) shows `detail` to the user. Do not add new error formats. `problem+json` (RFC 7807) with a global handler is only for the day a third party consumes the API. Details: `.claude/rules/fastapi.md`.

### Standards
- **Pagination:** `?page` (1-based) and `?page_size`. Max 100; default 50 (20 in orders, budgets, customers and invoicing). `GET /products` and import rows allow up to 500. `docs/specs/api_endpoints.md` says max 200: the code is the reference.
- **Rate Limiting:** In-process sliding window per signed-in user, or per client IP without a session (`backend/src/api/v1/rate_limit.py`), added as a route dependency. Over the limit it returns 429 with `Retry-After`, which the frontend uses for its countdown. The `X-RateLimit-*` headers in the spec are not implemented.
- **Authentication:** JWT in `HttpOnly`, `Secure`, `SameSite=Strict` cookies.
- **Concurrency:** All endpoints must be `async`.

## Testing (TDD)

### Core philosophy
- **Red-Green-Refactor:** Write the failing test first, then the minimum code to pass, then refactor.

### Frameworks
- **Backend:** `pytest` + `pytest-asyncio` + `httpx` (for integration); API e2e in `backend/e2e/`.
- **Frontend:** `Vitest` + `React Testing Library`; role leak check in `frontend/e2e/`.

### Requirements
- **Unit Tests:** Every logic in the `domain` layer must have >90% coverage.
- **Integration Tests:** All API endpoints in `backend/src/api/v1/*` must be tested against an async DB session (`backend/tests/integration/api/`).
- **Mocks:** Use `unittest.mock` or `pytest-mock` for external services (WhatsApp, Email) in tests.

## Personas

- **Code Reviewer:** Expert in DDD and Clean Code (`.claude/agents/code-reviewer.md`).
- **Security Auditor:** Specialist in OWASP and the 20 security items in `docs/specs/security.md` (`.claude/agents/security-auditor.md`).

## Skills

Project skills live in `.claude/skills/<name>/SKILL.md` (Claude Code reads it natively; Pi loads it through `.pi/settings.json`). Load the matching skill before starting a task it covers. Unsure which fits? Use `ask-matt`.

## Stack rules

Coding rules per stack, adapted from external guides to this repository, with a concrete "don't / do instead" for each. Read the file for the stack before writing or reviewing code in it. Claude Code also loads them on its own when it works on a matching file (`paths` in each file's front matter). If a rule file disagrees with this guide, this guide wins.

| Stack | Rules | Applies to |
|---|---|---|
| FastAPI | `.claude/rules/fastapi.md` | `backend/**/*.py` |
| REST API design | `.claude/rules/api-design.md` | `backend/src/api/`, `docs/specs/api_endpoints.md` |
| Python backend | `.claude/rules/python-backend.md` | `backend/`, `pdfgenerator/` |
| Database (transactions, races, SQL, migrations) | `.claude/rules/database.md` | `backend/src/data/`, `backend/src/api/`, `backend/migrations/` |
| React and TanStack Router | `.claude/rules/react.md` (full guide: `vercel-react-best-practices` skill) | `frontend/src/` |
| Chakra UI v3 | `.claude/rules/chakra-ui.md` | `frontend/src/**/*.tsx` |
| Pull requests | `.claude/rules/pull-requests.md` | Every PR |
