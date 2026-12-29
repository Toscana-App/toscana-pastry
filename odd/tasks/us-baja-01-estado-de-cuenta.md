# US-BAJA-01 — Estado de cuenta en `users` (base de la eliminación de cuenta)

Objetivo: que una cuenta pueda quedar `deactivated` o `deleted` y que, en ese estado, ningún token viejo sirva: ni el JWT de acceso vigente ni el refresh token. Es la base técnica de US-BAJA-02..04; no tiene pantalla.
Branch: sugerida `feat/us-baja-01-estado-de-cuenta`, **sobre `main` con #116, #117, #136, #140 y #172 mergeados**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: backend (domain + data + api) + docs (ADR) + migración. Esfuerzo: M.

## Historia

COMO dueño de Toscana
QUIERO que una cuenta pueda quedar desactivada o eliminada y que eso corte cualquier sesión abierta
PARA que pedir la baja deje a la persona sin acceso en el momento, sin esperar los 15 minutos del JWT.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** Doc "Arquitectura eliminación de cuenta toscana-pastry", https://claude.ai/artifact/AaKC3FDixoCFJ2q3MLXeTg (secciones 1, 3, 4, 6 "Defensa en profundidad", 8, 11 y 14 "US-BAJA-00").
- US de producto: Doc "US: Eliminación de cuenta", https://claude.ai/artifact/SfYu8NPwwouC2kBWreD9yX (US-BAJA-01 "Sin acceso", Definition of Done).
- Decisiones de Gaspar (2026-12-19, vía principal-engineer): ADR 0004 aprobado (estado en `users`); migración 0033 después de #116, #117, #121, #136 y #140.
- Código verificado en `main` (2d9243d, 2026-12-18):
  - `backend/src/api/v1/dependencies.py:33-67`: `get_current_user` carga por id y llama `set_rls_context`; no mira estado.
  - `backend/src/api/v1/auth/router.py` `refresh_token`: `rotate_session(token_repo, refresh_cookie)` sin cargar el usuario.
  - `backend/src/data/models.py:47-62` `UserORM`: sin estado; tiene `password_hash` (0030).
  - `backend/src/data/repositories/sql_user_repository.py`: `_to_domain`, `user_to_orm`, `save` con `merge`.
  - `backend/src/data/repositories/sql_refresh_token_repository.py`: `revoke_all_for_user(user_id)` **ya existe** (la arquitectura lo daba como faltante) y hace su propio `commit`.
  - `backend/migrations/`: `main` llega a 0032 (0030 password, 0031-0032 imágenes); 0027 está en #118/#136/#139 y 0028-0029 en #126/#127/#140. Libre: 0033.
  - `docs/adr/` tiene 0001-0003; 0003 (ADR-FORMAT: Estado, fecha, Decisor) entró con #121.

## Specs

- S1. `AccountStatus(StrEnum)` en `backend/src/domain/models.py` con `active`, `deactivated`, `deleted`; `User.status` con default `active`. Transiciones válidas (sección 4 de la arquitectura): `active → deactivated`, `deactivated → active`, `deactivated → deleted` (final).
- S2. Migración `backend/migrations/0033_account_deletion.sql` (formato de 0030: secciones portable / postgres only / downgrade comentado):
  - `users.status VARCHAR(16) NOT NULL DEFAULT 'active'` con `CHECK` sobre los tres valores.
  - `account_deletion_requests` (id, user_id FK users, status `pending|cancelled|completed`, requested_at, recoverable_until, due_at, completed_at, completed_by, cancelled_at) con índice único parcial `WHERE status = 'pending'` sobre `user_id`.
  - `account_deletion_events` append-only (id, request_id, kind `requested|cancelled|postponed|completed`, actor_id, reason NULL, created_at), sin datos personales.
  - RLS (postgres only) en las dos tablas nuevas: dueño (`user_id = app.current_user_id`) + admin, como 0026.
  - Columnas exactas: las de la sección 3 de la arquitectura.
- S3. ORM en `data/models.py` para las tres piezas; `user_to_orm` y `_to_domain` mapean `status`, así `save()` (merge) nunca vuelve una cuenta a `active`.
- S4. `get_current_user`: `deactivated` o `deleted` → 401 con el `detail` genérico de sesión inválida que deje #136 (`INVALID_SESSION_DETAIL`); sin queries extra (el usuario ya se carga).
- S5. `/auth/refresh`: carga el usuario dueño del refresh token; si no está `active` → 401 y borra las cookies de sesión.
- S6. ADR 0004 "Estado de cuenta en `users`", estado **Aceptada** (Gaspar, 2026-12-19): excepción a ADR 0001 porque el chequeo corre en cada request y en el login, antes del contexto RLS, y `users` está fuera de RLS.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | docs | ADR 0004 (S6) | `docs/adr/0004-account-status-on-users.md` (nuevo) | — | Formato de 0003; Estado "Aceptada", fecha 2026-12-19, Decisor Gaspar; contexto, decisión, alternativa descartada (derivar de `account_deletion_requests`, ADR 0001) y consecuencias | pending |
| T2 | domain | `AccountStatus` y `User.status` (S1) | `backend/src/domain/models.py`, `backend/tests/unit/domain/` (test nuevo de estado de cuenta) | — | Unit: default `active`; transiciones válidas pasan e inválidas (`deleted → active`, `active → deleted`) fallan; cobertura de dominio > 90 % | pending |
| T3 | data | Migración 0033 (S2) | `backend/migrations/0033_account_deletion.sql` (nuevo), `backend/tests/integration/data/test_migration_0033.py` (nuevo, patrón de `test_migration_0030`) | T2 | Sección portable aplica y se repite sin error; `status` existente queda `active`; un segundo `pending` del mismo usuario viola el índice; un `cancelled` + un `pending` conviven. Antes de abrir el PR, confirmar en `main` que 0033 sigue libre | pending |
| T4 | data | ORM y mapper con `status` (S3) | `backend/src/data/models.py`, `backend/src/data/repositories/sql_user_repository.py`, `backend/tests/integration/data/` (test nuevo de repositorio de usuarios) | T2, T3 | Integración: guardar un usuario `deactivated`, volver a cargarlo y hacer `save()` de otro cambio de perfil → sigue `deactivated` | pending |
| T5 | data (RLS) | Políticas de las tablas nuevas en la matriz | `backend/tests/integration/test_rls_policies.py` | T3 | Integración (Postgres): un `customer` no ve solicitudes ni eventos de otro usuario; admin ve todas (caso T15 de la US) | pending |
| T6 | api | `get_current_user` rechaza cuentas no activas (S4) | `backend/src/api/v1/dependencies.py`, `backend/tests/integration/api/test_account_status_api.py` (nuevo) | T4, #136 | Integración: con JWT de acceso vigente y cuenta `deactivated` o `deleted` → 401 en `GET /profile`, `/cart` y `/orders/mine` (caso T04); con `active` sigue 200; el `detail` no dice el estado | pending |
| T7 | api | `/auth/refresh` rechaza cuentas no activas (S5) | `backend/src/api/v1/auth/router.py`, `backend/src/domain/auth/sessions.py` (si el chequeo va en `rotate_session`), `backend/tests/integration/api/test_account_status_api.py` | T4 | Integración: refresh válido de una cuenta `deactivated` → 401 y `Set-Cookie` que borra `auth_token` y `refresh_token`; con `active` → 204 como hoy | pending |

## DoD

- [ ] TDD por tarea (test rojo primero).
- [ ] `uv run pytest -q` y `python backend/e2e/run.py` verdes; sin SQL en `domain`.
- [ ] Ningún endpoint existente cambia de comportamiento para cuentas `active` (suite completa verde sin tocar tests viejos, salvo fixtures de usuario).
- [ ] ADR 0004 en `docs/adr/`.
- [ ] Un PR, CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por #136** (reescribe `get_current_user` y define `INVALID_SESSION_DETAIL`), **#116 y #117** (`login_as` en tests y key funcs del rate limit), **#140** (modelos y auth) y **#172** (toca `auth/router.py`). #121 ya está en `main`.
- Desbloquea US-BAJA-02, 03 y 04 (las tres usan `status` y las tablas de 0033).
- `data/models.py` también lo tocan #126, #127 y #140 (sabores): rebase al final.

## Preguntas abiertas

- Ninguna. PB3 cerrada (2026-12-19): #172 se mergea antes de esta US.

## Log

- L1 (2026-12-19): backlog creado por el Scrum Master desde la arquitectura, la US de producto y el diseño UI/UX, contra `main` 2d9243d. Diferencias con la arquitectura: `revoke_all_for_user` ya existe; `main` ya tiene 0030-0032 y login con contraseña.
- L2 (2026-12-19): Gaspar aprobó las recomendaciones ("Sí, todo como recomendás", 04:01 UTC). PB3 cerrada: #172 entra a `main` antes de esta US.
