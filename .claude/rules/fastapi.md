---
paths:
  - "backend/**/*.py"
---

# FastAPI rules

Source: [zhanymkanov/fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices), adapted to this repository. `AGENTS.md` wins where the two differ; the "Not adopted" list at the end says where and why.

## Where code goes

| Don't | Do instead | Why |
|---|---|---|
| Put SQLAlchemy queries, price math or state transitions in `router.py` | Router: parse, authorize, call `domain/`, map errors. SQL in `data/repositories/`, rules in `domain/` | Layer rule in `AGENTS.md`; the domain stays testable without a DB |
| Create a new top-level folder for a feature | `api/v1/<feature>/{router,schemas,dependencies}.py`; extra helpers as `<topic>_service.py` in the same folder (`orders/receipt_service.py`) | One package per feature, like the rest of `api/v1/` |
| Reach into another feature's router | Import its dependency or schema explicitly (`from api.v1.coupons.dependencies import get_coupon_repository`) | Routers are entry points, not libraries |
| Add endpoints to `orders/router.py` or `calc/router.py` for an unrelated concern | Put the concern in its own feature package | Both files are already 1,400+ lines |

## Async and blocking work

| Don't | Do instead | Why |
|---|---|---|
| Define a route with plain `def` | `async def` for every route (`AGENTS.md`) | Repository rule |
| Call blocking code inside `async def` (`time.sleep`, `requests`, a sync SDK, file-heavy or CPU-heavy work) | `await asyncio.to_thread(fn, *args)` for a library with no async API | A blocking call freezes the event loop for every request |
| Call another HTTP service (pdfgenerator, AFRelay, a provider) with sync `httpx`/`requests` inside `to_thread`, or open a new client per call | One `httpx.AsyncClient` per service and process, created on first use and closed in the `lifespan`; the port is `async` and callers `await` it (`api/v1/pdf/dependencies.py`, `data/pdf/client.py`, PR #120) | Reuses connections and frees the threadpool |
| Read a whole upstream response into memory | Stream it and stop at a named byte cap (`MAX_PDF_RESPONSE_BYTES`), raising the service's error | A bad or hostile upstream cannot exhaust memory |
| Use `BackgroundTasks` for payments, invoices, stock or anything whose loss must be noticed | Do it inside the request and fail loudly; ask the user before adding a task queue | `BackgroundTasks` fails silently and dies with the process |
| Add Celery, Arq, RQ or another queue on your own | Ask first | New infrastructure is out of scope for a feature change |

## Pydantic schemas

| Don't | Do instead | Why |
|---|---|---|
| Validate lengths, ranges or formats by hand in the router | `Field(min_length=, max_length=, ge=, gt=, pattern=)`, `Literal`/`Enum`, `EmailStr` | One declaration validates, documents and returns a 422 |
| Leave a request `str` or `list` without an upper bound | `max_length` on every string and list, `ge`/`le` on every quantity; the caps are named module constants (`MAX_PORTAL_ORDER_ITEMS`, `MAX_DELIVERY_ADDRESS_LENGTH` in `orders/schemas.py`, PR #119). Emails: `EmailStr` with `max_length=320` (PR #117) | Unbounded input is a cheap denial of service and fills the database |
| Type a closed set of values as `str` and fall back to a default when the value is unknown | `Literal` or the domain `Enum`; an unknown value is a 422, never silently `"delivery"` (PR #119). When a `Literal` repeats a domain enum, say which one in a comment and keep them equal | Silent fallbacks turn client bugs into wrong orders |
| Tighten a request schema without checking its callers | Add an integration test that posts the exact payload the frontend builds (`test_orders_portal_api.py`, the `StepReview` payload, PR #119) | `extra="forbid"` and new caps break the frontend first |
| Use `float` for money, quantities or percentages | `Money`, `Qty`, `Pct` from `api/v1/money.py` | `AGENTS.md` prohibition |
| Accept unknown or computed fields in request bodies | `model_config = ConfigDict(extra="forbid")`; compute totals and snapshots on the server | `docs/specs/security.md` §8 |
| Raise `HTTPException` from a `field_validator` | Raise `ValueError` with a Spanish message; FastAPI turns it into a 422 | Keeps validation in the schema |
| Return an ORM object or a dict and hope it matches | Declare `response_model` (or the return type) and `status_code`; build the schema explicitly | The OpenAPI contract and the frontend types depend on it |

Every request body schema is validated once on input; every response is validated against `response_model` on output. Returning a schema instance does not skip that second pass, so keep large list responses lean.

## Errors

API errors use `HTTPException` with one shape: the right status code and a `detail` string in Spanish. `frontend/src/lib/api.ts` reads `detail` and turns it into `ApiError.message`, which the UI shows as is.

```python
order = await repository.get_by_id(order_id)
if order is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")

try:
    updated = apply_change(order, payload)
except OrderValidationError as exc:
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
```

When `detail=str(exc)`, the domain error's message is what the user reads, so write it in Spanish.

| Don't | Do instead | Why |
|---|---|---|
| Raise `HTTPException` from `domain/` | Raise a domain error (`OrderValidationError`, `InvalidTransitionError`) and map it in the router with `raise ... from exc` | The domain knows nothing about HTTP |
| Catch `Exception` in a route to return a generic 500 or 422 | Catch the specific domain error and pick its status | A broad catch hides bugs and returns the wrong status |
| Put a machine code in `detail` (`"out_of_stock"`, `"already_converted"`) | A Spanish sentence in `detail`. When the frontend must branch on the case, add a `code` field next to it: `JSONResponse(status_code=..., content={"code": "image_too_large", "detail": "La imagen supera el máximo de 5 MB"})`, as in `products/router.py` | `lib/api.ts` shows `detail` as is, so a bare code reaches the user. PRs #119 and #121 replaced codes no client read |
| Put a dict or list in `detail` | A string. When the client needs data to act (the duplicate in `customers/router.py`), return `JSONResponse(status_code=..., content={"detail": "<Spanish message>", "<field>": ...})` | `lib/api.ts` turns a non-string `detail` into raw JSON for the user |
| Use another key for the message (`error`, `message`) | Always `detail` | `lib/api.ts` reads `detail`, then `message`; with neither the user sees "An error occurred" |
| Build custom 422 bodies for schema validation | Let Pydantic and FastAPI return their default 422 (`detail` is a list of `{loc, msg}`) | `lib/api.ts` shows the first `msg`, and forms map `loc` to fields (`modules/settings/hooks/useSettings.ts`) |
| Add `problem+json` responses or a new error format | `HTTPException` with `detail` | One format for one client. The few `problem+json` handlers in `main.py` still carry `detail`, so they work; do not add more |
| Map an infrastructure error (database timeout, PDF service down) in every route | One `@app.exception_handler` in `main.py` that logs a warning (method, path, error class; no SQL parameters or tokens) and returns `await http_exception_handler(request, HTTPException(status_code=..., detail=...))` (`DatabaseQueryTimeoutError`, PR #110) | One place, the same `{"detail": ...}` body, and a trace of which endpoint failed (review of PR #110) |
| Write error messages in English or leak internals (SQL, stack traces, provider payloads) | Short Spanish message (`"Pedido no encontrado"`) | User-facing text is Spanish |

Status codes: 401 not signed in, 403 wrong role, 404 not found, 409 conflict with existing data or state (duplicate, already has a receipt, insufficient stock, or the request lost a race: already converted, already confirmed), 413 request or upload too large, 422 rejected input or a broken business rule, 429 rate limit, 503 an external service (PDF, Mercado Pago, AFRelay) is down or a database statement timed out. Do not use 400: PR #109 moved every router to 422.

About 40 older `detail` values in `orders/router.py`, `budgets/router.py`, `calc/router.py`, `webhooks/router.py` and `orders/dependencies.py` are still bare codes. `components/checkout/StepReview.tsx` branches on `order_window_closed` and `out_of_stock`, so change those only together with the frontend.

Older routes that put an object in `detail` (`auth/google.py`, `whatsapp/router.py`, `imports/dependencies.py`) or use `error` (insufficient stock in `orders/router.py`) may have callers that depend on that shape; leave them as they are unless the task changes them together with their callers.

Moving to `problem+json` (RFC 7807) with a global exception handler only makes sense if a third party starts consuming the API (an integration or a separate app). That is a separate decision, not something to do in passing.

## Dependencies

| Don't | Do instead | Why |
|---|---|---|
| Repeat "load X or 404" and ownership checks in several routes | One dependency per check (`get_<thing>_or_404`), chained from smaller ones (`get_current_user`, `require_admin`, the repository factory) | Written and tested once; FastAPI caches a dependency's result per request |
| Name the same path parameter differently across routes (`id`, `oid`, `order_id`) | One name per resource (`order_id`, `product_id`) | Chained dependencies match parameters by name |
| Write a new dependency as plain `def` | `async def`, also for small factories | Sync dependencies run in the threadpool. Existing `def` factories stay until a change touches them |
| Override behavior with module globals or `monkeypatch` in API tests | `app.dependency_overrides[dep] = fake` and reset it in `finally` (`tests/integration/api/test_rbac_api.py`) | The pattern the API tests already use |

## Configuration

| Don't | Do instead | Why |
|---|---|---|
| Call `os.getenv` outside `core/config.py` | Add the variable to `Settings` in `core/config.py` and read `settings.X` | One place lists every setting |
| Ship a new secret with a usable default for production | Add the check to `Settings.validate_for_startup()` | The API must refuse to start in `prod` with dev secrets |
| Turn on a development convenience by default (SQL echo, `/docs`, `init_db`, account auto-create, a default `DATABASE_URL`) | Enable it only with an explicit `ENVIRONMENT=dev` or its own flag; `prod` is the default (PR #118) | A forgotten variable must fail closed, not open |
| Parse an environment value with a bare `int(...)` that fails at import with a raw `ValueError` | Parse it in `Settings` and report a bad value from `validate_for_startup()` with the variable's name (review of PR #110) | A clear startup error instead of an import traceback |

## Database access

| Don't | Do instead | Why |
|---|---|---|
| Load whole tables and filter, sort, count or paginate in Python | Do it in the repository query (`where`, `join`, `order_by`, `limit/offset`, `func.count`) | The database is faster and memory stays flat |
| Use a sync session or a sync driver | `AsyncSession` from `data/db.py` (`get_db`) | Async-first (`AGENTS.md`) |
| Name a new table in singular | Plural snake_case like the existing tables (`orders`, `budget_items`); `_at` for timestamps | Consistency with `data/models.py` |
| Change the schema only in `models.py` | Model change plus a numbered SQL script in `backend/migrations/` (see Known traps in `AGENTS.md`) | `create_all` never alters existing tables |

Transactions, races, raw SQL and migrations are in `.claude/rules/database.md`. Pagination, rate limiting and authentication are in "API conventions" in `AGENTS.md`; URLs, methods and caching in `.claude/rules/api-design.md`.

## Tests

- API tests use `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` with `pytest-asyncio`. Do not use `TestClient` or `async_asgi_testclient`; `test_leads_api.py` still uses `TestClient` and is not a pattern to copy.
- Replace external services (Mercado Pago, WhatsApp, the PDF service, AFRelay) through `dependency_overrides` or `unittest.mock`; never call them from tests. When a port becomes `async`, make its fakes `async` too (PR #120); for an `httpx` client use `httpx.MockTransport` (`test_pdf_client.py`).
- Sign a test client in with `login_as(client, email=..., google_id=...)` from `tests/session_support.py`. There is no credential-less login endpoint (PR #116).
- A new public route (no session) goes into `PUBLIC_ROUTES` in `tests/integration/api/test_public_routes_allowlist.py` in the same PR; every other route must answer 401 without a session (PR #116).
- Test both roles (`negocio`, `cliente`) on any endpoint that returns prices.

## Not adopted from the source

| Source advice | Repository choice | Reason |
|---|---|---|
| Use `def` routes for blocking I/O | `async def` plus `asyncio.to_thread` | `AGENTS.md`: all endpoints are async |
| One `BaseSettings` class per module | Single `Settings` class in `core/config.py` | `pydantic-settings` is not a dependency |
| Singular table names | Plural | Every existing table is plural |
| Alembic migrations | Numbered SQL scripts applied by hand | No migration runner in the repo |
| `ruff check --fix` / `ruff format` | Not enforced | Ruff is not a dependency and CI does not run it; adding it is a separate decision |
| SQLAlchemy `naming_convention` on metadata | Not set | Changing it renames constraints and needs a migration |
