# Readiness probe GET /ready — DB check, 503 when the DB is down

Objetivo: distinguir "proceso vivo" de "listo para servir" con un readiness probe público que chequea la DB, cerrando el hueco de spec que hoy deja a `GET /health` como única señal (verde falso con la DB caída). Backend únicamente, sin migración ni dependencia nueva.
Baseline: `origin/main` @ `f3557bce` (2026-12-30).
Branch: `feature/ready-probe` sobre `origin/main`. Delivery: 1 PR (T1–T2), draft desde el primer commit.

## Estado actual (evidencia en origin/main)

- `backend/src/main.py:218-220` `health()` devuelve `{"status": "healthy"}` sin tocar dependencias. Está montado en la app raíz (`GET /health`), no bajo el prefix `/api/v1` de los routers (`main.py:125+`).
- `docs/specs/api_endpoints.md:85-86`: `GET /api/v1/health` = liveness sin dependencias; `GET /api/v1/ready` = readiness chequea DB → `{"status":"ready","db":true}`, 200/503, sin auth. `docs/specs/security.md:67` lista en la allowlist pública `GET /health` y `GET /ready` (forma raíz).
- Sin handler de readiness en `backend/src/` (solo `assert_schema_ready` en `data/db.py:112`, chequeo de arranque).
- `backend/tests/integration/api/test_public_routes_allowlist.py:19-42` `PUBLIC_ROUTES` contiene `("GET", "/health")` y ninguna entrada `/ready`; el test exige que toda ruta no listada responda 401 sin sesión y que toda ruta listada exista en el OpenAPI.
- `backend/src/main.py:55-59` ya importa el `engine` compartido de `data.db`; `data/db.py:46-68` acota cada statement con `statement_timeout` (`DB_STATEMENT_TIMEOUT_MS`), así que un probe sobre ese engine hereda una cota temporal.
- Sin consumidor de `/ready` en el repo (`infra/`, `.github/`, frontend, compose): agregado aditivo, no puede romper un caller existente.

## Specs

- **S1. Readiness en raíz.** `GET /ready` montado en la app, al lado de `GET /health` (D1). Público, sin autenticación.
- **S2. Probe puro de conectividad.** Ejecuta un chequeo mínimo de conectividad sobre el `engine` compartido existente (p. ej. `SELECT 1` vía `engine.connect()`), sin sesión request-scoped (`get_db`), sin leer filas de aplicación, sin decisión de negocio. Hereda el `statement_timeout` del engine: una DB colgada sale acotada, nunca colgada.
- **S3. Respuestas.** DB alcanzable → `200 {"status":"ready","db":true}`. DB inalcanzable/caída → `503 {"status":"not_ready","db":false}`, cuerpo genérico: sin texto de excepción ni detalles de conexión (detalle solo en log). Ante cualquier excepción del probe: 503, nunca 500.
- **S4. Liveness intacto.** `GET /health` sin cambios (200, sin acceso a DB).
- **S5. Allowlist.** `("GET", "/ready")` agregado explícitamente a `PUBLIC_ROUTES` en el test de allowlist; el resto de rutas sigue exigiendo sesión (401).

## Decisiones

- **D1. Ruta raíz `/ready`** (aprobada por Gaspar, 2026-12-30). Consistente con el `health` real y con `security.md:67`; la tabla de `api_endpoints.md` escribe `/api/v1/ready` pero el código no usa ese prefix para health. Si se prefiere `/api/v1/ready`, es un cambio de una línea de montaje + entrada de allowlist.
- **D2. Cuerpo 503.** `{"status":"not_ready","db":false}` (aprobado). El 200 usa el shape exacto de la spec: `{"status":"ready","db":true}`.
- **D3. Tests sin detener Postgres.** El caso 503 se simula con un engine inválido/monkeypatch sobre el engine usado por el handler; el caso 200 usa el engine real de los tests de integración. Nada de parar el servicio de base.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: este ODD + brief | `odd/tasks/ready-probe.md`, `odd/briefs/ready-probe.md` | — | Archivos creados contra baseline `f3557bce`; el implementador los incluye en su PR (no están en `origin/main`) | Status: DONE [creado 2026-12-30] |
| T1 | Handler `GET /ready` | `backend/src/main.py` (handler al lado de `health`, sobre el `engine` importado) | — | 200 con DB arriba; 503 genérico con DB caída (sin filtrar error); `/health` intacto; sin `get_db`, sin lectura de filas | Status: DONE |
| T2 | Tests y allowlist | `backend/tests/integration/api/test_ready_api.py` (nuevo), `backend/tests/integration/api/test_public_routes_allowlist.py` (`PUBLIC_ROUTES` + `/ready`) | T1 | 200 + 503 acotado (engine inválido/monkeypatch); allowlist pasa; suite backend + e2e verdes | Status: DONE |

## Status

- Baseline de verificación: `origin/main` @ `f3557bce` (2026-12-30).
- Orden de delivery: T0 → T1 → T2, un solo PR `feature/ready-probe`, draft desde el primer commit.
- Kanvas: registrar en `proposed` (grupo CI) con la CLI desde un worktree limpio sobre `origin/main` (el checkout principal está en una rama con cambios de board ajenos sin commitear).

## Log

- L1 (2026-12-30): propuesta de product-analyst auditada contra `origin/main` @ `f3557bce`. Confirmado: solo `health` sin dependencias; spec define `/ready` con 503; allowlist sin entrada; engine compartido con `statement_timeout`.
- L2 (2026-12-30): OK de Gaspar incluido D1 (raíz `/ready`). ODD y brief creados; registro en Kanvas desde worktree limpio sobre `origin/main`, sin tocar los cambios de board en la rama actual.
- L3: T1+T2 implementados TDD (rojo 404 → verde). Handler `ready()` al lado de `health()` en `main.py` sobre el `engine` compartido (`SELECT 1` vía `engine.connect()`), excepción amplia → 503 genérico logueado, nunca 500; `PUBLIC_ROUTES` + `("GET", "/ready")`; tests con engine real de tests (200) y engine monkeypatched que falla (503 sin filtrar el error). Gates: `ruff format --check .` OK (475 files), `ruff check` OK en archivos tocados, `pytest -q -n 4 --dist loadgroup`: 3458 passed, 2 failed solo en `test_order_window_api.py` (pre-existentes TZ, el diff no lo toca).
- L4: Review de code-reviewer (PR #250): Medium — `statement_timeout` no acota conexión/pool, 503 tardaba 60,3 s con DB colgada. Fix: probe envuelto en `asyncio.timeout(3)` dentro del `try` (TimeoutError → 503 genérico) + test con `connect` colgado (`elapsed < 4.0`). Targeted: 6 passed; ruff format/check OK.
