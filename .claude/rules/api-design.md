---
paths:
  - "backend/src/api/**/*.py"
  - "backend/src/main.py"
  - "docs/specs/api_endpoints.md"
---

# REST API design rules

Source: [Mastering REST API best practices in Python](https://dev.to/biswajitfsd/mastering-rest-api-best-practices-in-python-5bda) (Flask examples), translated to FastAPI and this repository. `AGENTS.md` ("API conventions") wins where they differ. Error format, schemas and dependencies are in `.claude/rules/fastapi.md`.

## URLs

| Don't | Do instead | Why |
|---|---|---|
| Verbs or mixed casing in resource URLs (`/getProducts`, `/API/Products`) | Plural, lowercase, kebab-case English nouns under `/api/v1` (`/products`, `/business-applications`) | One predictable pattern; frontend routes are Spanish, API paths are English |
| Generic or inconsistent path parameters (`{id}`, `{oid}`) in new routes | `{<resource>_id}` in snake_case (`{order_id}`, `{budget_id}`) | Dependencies chain by parameter name. Older `{id}` routes in `orders/` and `leads/` stay as they are |
| Nest deeper than one parent (`/customers/{customer_id}/orders/{order_id}/items/{item_id}`) | One level (`/orders/{order_id}/receipt`); reach deeper objects through their own resource | Short URLs, simple dependencies |
| Squeeze a non-CRUD action into a `PATCH` of an unrelated field | `POST /<resource>/{<resource>_id}/<action>` in kebab-case, as `/budgets/{budget_id}/recalculate` and `/orders/{order_id}/receipt/confirm` | The existing pattern for actions |
| Filters in the path (`/orders/status/pending`) | Query parameters in snake_case (`?status=pending&date_from=2026-12-01&q=ana`), as the orders list does | Combinable and optional |
| A new `/api/v2` or a version per route | Keep everything under `/api/v1` (set once in `main.py`); ask before a breaking change to a response | One client, deployed together |

## Methods and success codes

| Method | Use | Success code |
|---|---|---|
| `GET` | Read; never changes data | 200 |
| `POST` | Create (returns the created resource) or run an action | 201 on create (`status_code=status.HTTP_201_CREATED`), 200 for actions |
| `PATCH` | Partial update, the usual update in this API | 200 with the updated resource |
| `PUT` | Replace the whole resource (settings-like documents) | 200 |
| `DELETE` | Delete | 204 with no body |

Errors: `HTTPException` with the right status and a Spanish `detail` (`.claude/rules/fastapi.md`, "Errors").

## Input and messages

| Don't | Do instead | Why |
|---|---|---|
| Trust any field from the client | Validate everything in the Pydantic schema (types, ranges, lengths, enums, `extra="forbid"`) | "Trust no one": invalid input stops before the domain |
| Error messages that only say what is wrong (`"invalid"`) | Say what to fix, in Spanish (`"El teléfono debe tener 10 dígitos"`) | The portal shows `detail` to the user as is |
| Accept a request body of any size | `MaxBodySizeMiddleware` (`api/v1/body_size.py`, 6 MiB, 413 with a Spanish `detail`) covers every route, chunked bodies included; do not add per-route size checks for JSON (PR #119) | Body size is checked before parsing |
| `await file.read()` on an upload | `read_upload_capped(file, MAX_..._BYTES)` from `api/v1/uploads.py`, then compare the length with the cap (PR #119) | `read()` loads the whole file into memory before any check |
| Write user-entered text into a CSV export as is | Pass every text column through `csv_safe` from `api/v1/csv_export.py`; leave amounts, dates and quantities alone (PR #115) | A name like `=HYPERLINK(...)` runs as a formula in Excel |
| Return or count rows a role must not see in lists, facets or totals | Apply the same role filter to the list and to its counts (`category_counts`/`tag_counts` with `published_only`, PR #115) | A count leaks what the list hides |

## Auth, CORS and rate limiting

| Don't | Do instead | Why |
|---|---|---|
| Read a token from the `Authorization: Bearer` header | JWT in `HttpOnly`, `Secure`, `SameSite=Strict` cookies through `get_current_user` | `AGENTS.md` and `docs/specs/security.md` |
| A private route without an auth dependency | Declare `get_current_user`, `require_admin` or the role dependency on every non-public route; put public routes in a `public_router` under `/public/...` (as `delivery/router.py`) | Public surface is explicit and reviewable |
| A new public route that is not in the allow-list test | Add it to `PUBLIC_ROUTES` in `tests/integration/api/test_public_routes_allowlist.py`, with a comment saying why it is public (PR #116) | The test fails for any route that answers without a session |
| A sign-in that trusts an identifier from the body (email, `google_id`) without a credential | Only Google sign-in creates sessions; tests use `login_as` (PR #116) | That endpoint let anyone sign in as any user (audit finding #1) |
| Return 403 when nobody is signed in | 401 not signed in, 403 signed in with the wrong role | Lets the frontend refresh the session or show "no access" |
| `allow_origins=["*"]` or per-route CORS | Origins only from `settings.CORS_ORIGINS` (`CORS_ORIGINS` env var) | Credentials are sent with cookies; a wildcard would expose them |
| A new limiter library or `X-RateLimit-*` headers | A module-level `SlidingWindowRateLimiter` from `api/v1/rate_limit.py` added as `dependencies=[Depends(limiter.dependency())]` on public, auth or expensive routes, as in `pdf/router.py` and `delivery/router.py` | In-process limiter; the 429 has no rate headers (`AGENTS.md`) |
| One limiter on a whole router, shared by unrelated routes | One limiter per route, with its budget as named constants (`GOOGLE_SIGNIN_MAX_PER_HOUR`); `key_func=client_ip_key` for anonymous and pre-login routes, the default `user_or_ip_key` for signed-in ones (PR #117) | A shared bucket let `/me` and `/refresh` use up the sign-in budget |
| A custom 429 message | The limiter's `RATE_LIMITED_DETAIL` | It does not promise a wait time the window may not match |

## Caching

| Don't | Do instead | Why |
|---|---|---|
| A server-side response cache (decorator, dict, Redis) | Compute on every request; set `Cache-Control` where it matters | Prices are derived on every read and differ by role (`PRODUCT.md`); a cached response can leak the wrong price list |
| Leave tokens, personal data or delivery links cacheable | `Cache-Control: no-store` (`delivery/router.py`) | Shared devices and proxies |
| Re-send unchanged binaries | `ETag` plus `Cache-Control: private, max-age=0, must-revalidate` (`pdf/router.py`) | Saves mobile data on PDFs |

## Documentation and tests

- FastAPI generates the OpenAPI docs: give each route `response_model`, `status_code` and a `summary` when the path does not say enough; tags are set once on the feature's `APIRouter`. Update `docs/specs/api_endpoints.md` when you add or change an endpoint.
- Each endpoint's integration tests cover the success path, invalid input (422), a missing resource (404), the wrong role (403) and no session (401), plus both price roles when prices are returned. Endpoints that change state also cover the conflict a second, concurrent request gets (409, see `.claude/rules/database.md`).

## Not adopted from the source

| Source advice | Repository choice | Reason |
|---|---|---|
| Flask, Flask-Limiter, Flask-CORS, Flask-Caching examples | FastAPI equivalents above | The backend is FastAPI |
| `Authorization: Bearer` tokens | HttpOnly cookies | `docs/specs/security.md` |
| `@limiter.limit("5 per minute")` | `SlidingWindowRateLimiter` per route | Already in the code; no new dependency |
| Response caching with `@cache.cached` | No server cache | Role-dependent, always-derived prices |
| 400 for every bad input, `{"message": ...}` bodies | Pydantic's 422 and `detail` | FastAPI default and what `lib/api.ts` reads |
| Log every request with a `before_request` hook | Log in the code path that matters, without tokens or personal data | No request-logging middleware today; adding one is a code change |
| Blue/green deployments | Out of scope | Deployment, not code rules |
