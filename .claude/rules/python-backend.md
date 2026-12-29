---
paths:
  - "backend/**/*.py"
  - "pdfgenerator/**/*.py"
---

# Python backend rules

Source: [Clean coding guideline for Python backend development](https://medium.com/@sharmapraveen91/clean-coding-guideline-for-python-backend-development-559a994afea3), adapted to this repository. `AGENTS.md` wins where the two differ. FastAPI-specific rules are in `.claude/rules/fastapi.md`.

## Names

| Don't | Do instead | Why |
|---|---|---|
| Vague or abbreviated names (`calc(a, b)`, `data`, `tmp`, `res`) | A verb plus the thing for functions (`derive_product_price`, `plan_order_deductions`), a noun for values (`unit_price`, `line_total`) | The name should say what is computed |
| Invent a new word for a domain concept | Reuse the term already in `domain/` and the PRD (`audience`, `price list`, `budget`, `snapshot`) | One concept, one name across layers |
| Rename existing API fields (`total_costos`, `ganancia`) while touching nearby code | Keep public field names; new identifiers in English | The frontend and stored snapshots depend on them |

## Functions

| Don't | Do instead | Why |
|---|---|---|
| One function that validates, prices, persists and notifies | One job per function; compose them in a use case (`domain/use_cases/`) or the router | Each piece can be tested alone |
| Long functions with a comment per block | Extract each block into a named function; aim for under ~20 lines (source guideline, not a hard limit) | The extracted name replaces the comment |
| Deep `if` nesting | Guard clauses and early `return`/`raise` | The main path reads top to bottom |
| Mutate domain objects | Frozen dataclasses and `dataclasses.replace` (`domain/use_cases/upload_receipt.py`) | Pure functions, predictable tests |
| Read the clock inside domain logic (`datetime.now()`) | Take `now` as a parameter; in routes inject `get_now` (`api/v1/orders/dependencies.py`) | Deterministic tests |
| Naive datetimes | `datetime.now(datetime.UTC)` and timezone-aware values | Mixing naive and aware datetimes raises or shifts hours |

## No duplication

| Don't | Do instead | Why |
|---|---|---|
| Re-implement rounding, cents conversion or price derivation | `round_to_step` and the `quantize(..., ROUND_HALF_UP)` helpers in `domain/pricing.py`, `decimal_to_cents`/`format_money_cents` in `api/v1/money.py`, `derive_product_price` and `domain/pricing_service.py` | Two formulas drift and prices stop matching |
| Copy a block from another router | Move the shared part to `domain/` (rules) or a repository (queries) and call it from both | One fix, one place |
| Write a new guard or helper without looking for an existing one | Reuse the shared ones: `csv_safe` (`api/v1/csv_export.py`), `read_upload_capped` (`api/v1/uploads.py`), `contains_pattern` (`data/accent.py`), the limiters and key functions in `api/v1/rate_limit.py`. When you find a second copy, merge both into one module in the same PR | PR #115 found two CSV guards, one missing `\r`; PR #119 found the upload loop copied twice |

## Constants

| Don't | Do instead | Why |
|---|---|---|
| Magic numbers or strings (`* 0.21`, `5 * 1024 * 1024`, `"admin"`) | A module constant (`MAX_RECEIPT_BYTES`), an `Enum` (`UserRole`, `OrderStatus`) or a `Settings` field | The name explains the value and changes in one place |
| Inline limits, caps or lock keys (`max_length=300`, `le=999`, `pg_advisory_xact_lock(42)`) | Named constants with a comment that cites their source (`MAX_PORTAL_ORDER_ITEMS`, `WHATSAPP_DAILY_LIMIT_LOCK_KEY`, `# Budgets from docs/specs/security.md §11`) | Security limits get reviewed and tuned; they must be easy to find |
| Copy a user-facing message into several routes and tests | A module constant (`RATE_LIMITED_DETAIL`, `DATABASE_TIMEOUT_DETAIL`, `INGREDIENT_IN_USE_DETAIL`) that tests import | Changing the wording does not break tests one by one |
| Hard-code business values the shop can change (markups, steps, windows) | Read them from business settings | The PRD keeps them configurable |

## Types

| Don't | Do instead | Why |
|---|---|---|
| Untyped parameters or missing return types | Type hints on every signature, including `-> None` | `AGENTS.md` requires strict typing |
| `float` or `Union[int, float]` for amounts | `Decimal` in domain code, `Money`/`Qty`/`Pct` in schemas | `AGENTS.md` prohibition |
| `Any` or bare `dict` as a domain return type | A dataclass or a typed `TypedDict` | Callers know what they get |

## Errors and logging

| Don't | Do instead | Why |
|---|---|---|
| `except Exception:` that swallows, returns `None` or logs and continues | Catch the specific exception (`ValueError`, `InsufficientStockError`, `PaymentProviderError`) | Hidden failures corrupt orders and stock |
| `except Exception:` for cleanup without re-raising | Clean up (rollback, delete the written file) and `raise`, as in `domain/use_cases/upload_receipt.py` | The caller still learns that it failed |
| Lose the cause when re-raising | `raise NewError(...) from exc` | Keeps the original traceback |
| `print()` | `logger = logging.getLogger(__name__)`; never log tokens, passwords, CUIT or card data | Logs are the only trace in production |
| Answer a 5xx or 503 without a log line | `logger.warning` (or `exception` for a 500) with the method, path and error class before responding | Without it nobody knows which endpoint or query failed (review of PR #110) |
| New exception types that inherit from `Exception` for invalid input | Subclass `ValueError` or an existing domain error (`InvalidTransitionError`) | Matches `domain/` and the router mappings |

## Comments and docstrings

- Comments say why, not what: a business reason, a PRD or spec reference, a workaround. Delete comments that repeat the code.
- Public domain functions get a docstring with purpose, arguments and return value when the name and types do not say it all.
- Comments and docstrings are in English (`AGENTS.md`). User-facing strings stay in Spanish.

## Tooling and documentation decisions

Read the ADR before touching the matching area. Active today: Ruff's config in `backend/pyproject.toml` and the `pre-commit` hook, which blocks a commit that leaves a file unformatted or adds Ruff violations to it. CI also runs `ruff format --check`. Ruff lint in CI, mypy and coverage are decided but not active: do not add them in passing and do not report them as run. The merge gate is whatever `.github/workflows/` runs.

| Area | ADR |
|---|---|
| Lint, format, import order, layer imports | `docs/adr/0004-ruff-as-only-linter-and-formatter.md` |
| Type checking | `docs/adr/0005-mypy-strict-in-domain-first.md` |
| Docstrings and comments | `docs/adr/0006-selective-google-style-docstrings.md` |
| Where documentation lives | `docs/adr/0007-markdown-docs-without-mkdocs-site.md` |
| CI gates, coverage, pre-commit hook | `docs/adr/0008-backend-quality-gates-in-ci.md` |

## Refactoring and tests

- Refactor the code you touch for the task; leave unrelated files alone (stay in scope, `AGENTS.md`). Propose larger refactors to the user instead.
- Write the failing test first (TDD). Domain logic goes in `tests/unit/domain/`, endpoints in `tests/integration/api/`.

## Not adopted from the source

| Source advice | Repository choice | Reason |
|---|---|---|
| `Union[int, float]` in the type-hint example | `Decimal` / `Money` | Floats are banned for money |
| "Refactor often" in general | Refactor only inside the task's scope | `AGENTS.md`: stay in scope |
| Log with `print` in the error example | `logging` | No `print` in backend code |
