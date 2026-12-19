# US-SEC-01 — Eliminar el login sin credencial (crítico)

Objetivo: que el único login sea Google y que nadie pueda obtener la sesión de otra cuenta (admin incluida) mandando solo un email o un `google_id`.
Branch: sugerida `fix/us-sec-01-login-sin-credencial` desde `main` actualizado. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend), `python backend/e2e/run.py`.
Capas: backend + e2e. Sin frontend (el frontend no usa `/auth/login`). Esfuerzo: S.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que el único login sea Google (`/auth/google/signin`)
PARA que nadie obtenga una sesión de otra cuenta, admin incluida, con solo un email o un `google_id`.

## Fuente de verdad

- Diseño: Claude Doc "Arquitectura de seguridad toscana-pastry", G1 y US-SEC-01 (hallazgo #1, crítico).
- Doble check backend: veredicto "Cumple", con ajustes de TDD y allow-list.
- `docs/specs/security.md` §6 (allow-list pública, sin `/auth/login`).
- Código verificado en `main` (`c6f2c36`): `backend/src/api/v1/auth/router.py:35-56` (`login`), `backend/src/domain/use_cases/authenticate_user.py`, export en `backend/src/domain/use_cases/__init__.py:1` y `__all__`, `backend/e2e/cases.py:51` (`make_client` llama a `/api/v1/auth/login`; el diseño decía `:41`).

## Specs

- S1. `POST /api/v1/auth/login` deja de existir (404 o 405).
- S2. Se borran `AuthRequest`/`AuthResponse` si quedan sin uso y el use case `AuthenticateUser` con su export.
- S3. El e2e crea la sesión sin HTTP: `start_session` sobre la base throwaway y cookies puestas en el `httpx.AsyncClient`.
- S4. Ninguna ruta fuera del allow-list público responde sin cookie con algo distinto de 401 (`security.md` §6).
- S5. Al desplegar: revocar todos los refresh tokens, rotar `SECRET_KEY` y `REFRESH_SECRET_KEY`, revisar admins y cuentas sin `google_id` real (D9).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (test) | Test rojo: `POST /api/v1/auth/login` → 404/405 | `backend/tests/integration/api/test_auth_api.py` | — | El test falla en `main` (hoy responde 200) | pending |
| T2 | backend (test) | Test de regresión del allow-list: recorre el OpenAPI y, sin cookie, toda ruta fuera de la lista da 401. Si ya existe uno, dejarlo en verde | `backend/tests/integration/api/` (archivo nuevo o existente) | P15 | La lista pública está escrita en el test y Gaspar la revisa en el PR; el test pasa | pending |
| T3 | e2e | `make_client` mintea la sesión con `start_session` sobre la base throwaway y setea las cookies | `backend/e2e/cases.py` | — | `python backend/e2e/run.py` verde sin llamar a `/auth/login` | pending |
| T4 | backend (test) | Migrar los tests de integración que llaman a `/api/v1/auth/login` a un fixture equivalente | `backend/tests/integration/**` (ubicarlos con CodeGraph) | — | Ningún test llama a `/auth/login`; suite verde | pending |
| T5 | backend | Borrar `login`, `AuthRequest`/`AuthResponse` si quedan sin uso, `AuthenticateUser` y su export | `api/v1/auth/router.py`, `api/v1/auth/schemas.py`, `domain/use_cases/authenticate_user.py`, `domain/use_cases/__init__.py` | T1, T3, T4 | T1 en verde; nadie importa `AuthenticateUser`; suite y e2e verdes | pending |
| T6 | docs | Checklist de despliegue (S5) en la descripción del PR | descripción del PR | P3 | El PR lista los 3 pasos de S5 y la consulta de cuentas sin `google_id` real | pending |

Orden: T1 → T2 → T3 + T4 → T5 → T6.

## DoD

- [ ] TDD: T1 rojo observado antes de T5.
- [ ] `cd backend && uv run pytest -q` verde y `python backend/e2e/run.py` verde.
- [ ] Sin código muerto del login (schemas, use case, export).
- [ ] El allow-list del test coincide con las rutas públicas reales y está revisado por Gaspar.
- [ ] Un PR, descripción Antes/Después, CI verde. El merge lo hace Gaspar.
- [ ] Log de este archivo actualizado.

## Dependencias

- Ninguna US previa. Va primero.
- Comparte `api/v1/auth/router.py` con US-SEC-04: mergear 01 antes.
- La rotación de secretos de S5 se apoya en la validación de US-SEC-02, pero no la bloquea.

## Preguntas abiertas

- P3 (D3, D9): ¿confirmás borrar el endpoint (no dejarlo detrás de un flag) y revocar todas las sesiones al desplegar?
- P15: `security.md` §6 lista rutas que el router de auth no tiene (`/auth/magic-link`, `/auth/verify`, `/auth/purchase/redeem`). ¿Armamos la lista pública del test desde el código y la revisás en el PR?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño y el doble check (pedido de Gaspar relevado desde el canal backend-architect, sin cita textual). Rutas del router de auth en `main`: `/login`, `/me`, `/refresh`, `/logout`.
