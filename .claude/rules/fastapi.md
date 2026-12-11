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
| Call blocking code inside `async def` (`time.sleep`, `requests`, a sync SDK, file-heavy or CPU-heavy work such as PDF rendering) | `await asyncio.to_thread(fn, *args)`, as in `pdf/router.py` and `orders/router.py` | A blocking call freezes the event loop for every request |
| Use `BackgroundTasks` for payments, invoices, stock or anything whose loss must be noticed | Do it inside the request and fail loudly; ask the user before adding a task queue | `BackgroundTasks` fails silently and dies with the process |
| Add Celery, Arq, RQ or another queue on your own | Ask first | New infrastructure is out of scope for a feature change |

## Pydantic schemas

| Don't | Do instead | Why |
|---|---|---|
| Validate lengths, ranges or formats by hand in the router | `Field(min_length=, max_length=, ge=, gt=, pattern=)`, `Literal`/`Enum`, `EmailStr` | One declaration validates, documents and returns a 422 |
| Use `float` for money, quantities or percentages | `Money`, `Qty`, `Pct` from `api/v1/money.py` | `AGENTS.md` prohibition |
| Accept unknown or computed fields in request bodies | `model_config = ConfigDict(extra="forbid")`; compute totals and snapshots on the server | `docs/specs/security.md` §8 |
| Raise `HTTPException` from a `field_validator` | Raise `ValueError` with a Spanish message; FastAPI turns it into a 422 | Keeps validation in the schema |
| Return an ORM object or a dict and hope it matches | Declare `response_model` (or the return type) and `status_code`; build the schema explicitly | The OpenAPI contract and the frontend types depend on it |

Every request body schema is validated once on input; every response is validated against `response_model` on output. Returning a schema instance does not skip that second pass, so keep large list responses lean.

## Errors

| Don't | Do instead | Why |
|---|---|---|
| Raise `HTTPException` from `domain/` | Raise a domain error (`OrderValidationError`, `InvalidTransitionError`) and map it in the router with `raise ... from exc` | The domain knows nothing about HTTP |
| Catch `Exception` in a route to return a generic 500 or 400 | Catch the specific domain error and pick its status (404, 409, 422) | A broad catch hides bugs and returns the wrong status |
| Write error messages in English or leak internals (SQL, stack traces, provider payloads) | Short Spanish message for the user (`"Pedido no encontrado"`) | User-facing text is Spanish (`AGENTS.md`) |

`AGENTS.md` sets `problem+json` (RFC 7807) as the error format, while most routers raise `HTTPException(detail="...")` and only a few handlers in `main.py` return `problem+json`. Until that is settled, use the shape the router you are editing already uses and do not convert other routes in passing.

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

## Database access

| Don't | Do instead | Why |
|---|---|---|
| Load whole tables and filter, sort, count or paginate in Python | Do it in the repository query (`where`, `join`, `order_by`, `limit/offset`, `func.count`) | The database is faster and memory stays flat |
| Use a sync session or a sync driver | `AsyncSession` from `data/db.py` (`get_db`) | Async-first (`AGENTS.md`) |
| Name a new table in singular | Plural snake_case like the existing tables (`orders`, `budget_items`); `_at` for timestamps | Consistency with `data/models.py` |
| Change the schema only in `models.py` | Model change plus a numbered SQL script in `backend/migrations/` (see Known traps in `AGENTS.md`) | `create_all` never alters existing tables |

Pagination, rate limiting, authentication and the error format are in "API conventions" in `AGENTS.md`.

## Tests

- API tests use `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` with `pytest-asyncio`. Do not use `TestClient` or `async_asgi_testclient`; `test_leads_api.py` still uses `TestClient` and is not a pattern to copy.
- Replace external services (Mercado Pago, WhatsApp, the PDF service, AFRelay) through `dependency_overrides` or `unittest.mock`; never call them from tests.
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
| Hide `/docs` and `/openapi.json` outside dev | Exposed today | Code change, pending a decision |
