# US-SEC-16 — Cookies de sesión de vida corta y logout que corta el acceso

Objetivo: que la cookie de acceso no viva más que el token que lleva, y que cerrar sesión deje de dar acceso según lo que decida Gaspar en P23.
Branch: sugerida `fix/us-sec-16-cookies-sesion`, sobre `main` con #116 mergeado (toca el router de auth). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`.
Capas: backend + frontend (solo tests). Un solo PR. Esfuerzo: S. Riesgo: medio.
Medida de Gaspar: 13 "Protegé las cookies".

## Historia

COMO cliente o admin de Toscana
QUIERO que al cerrar sesión nadie pueda seguir usando mi sesión
PARA que una cookie copiada o una compu compartida no den acceso.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 13.
- `docs/specs/security.md` §9 (cookie `HttpOnly`, `Secure`, `SameSite=Strict`, TTL corto, logout con invalidación server-side).
- Código verificado en `main` (`c6f2c36`):
  - `backend/src/api/v1/auth/cookies.py`: flags correctos (`httponly`, `secure`, `samesite="strict"`). La cookie `auth_token` usa `max_age = REFRESH_TOKEN_EXPIRE_DAYS` (7 días) aunque el JWT vence en `ACCESS_TOKEN_EXPIRE_MINUTES` (15).
  - `backend/src/domain/auth/sessions.py` (`end_session`): el logout revoca la familia del refresh token; el access token sigue siendo válido hasta que vence.
  - `frontend/src/lib/api.ts`: `refreshSession()` ya renueva la sesión ante un 401.

## Specs

- S1. `auth_token` con `max_age` igual a `ACCESS_TOKEN_EXPIRE_MINUTES` en segundos. `refresh_token` sin cambios.
- S2. Logout según P23: (a) el access token deja de servir al instante (lista de revocados con vida igual al vencimiento del token, como dice §9; el mecanismo lo define la arquitectura) o (b) se acepta la ventana de 15 minutos y se escribe en §9.
- S3. El front sigue renovando la sesión sin que el usuario lo note cuando vence la cookie de acceso.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Vida de la cookie (S1) | `backend/src/api/v1/auth/cookies.py`, `backend/tests/integration/api/test_auth_api.py` | #116 | Test rojo primero: `Set-Cookie` de `auth_token` con `Max-Age=900` (con el default) y los tres flags | pending |
| T2 | backend | Logout que corta el acceso (S2, opción a) | según arquitectura (`domain/auth/`, `api/v1/dependencies.py`, repositorio) | P23 | Después de `POST /auth/logout`, el access token anterior → 401 | blocked (P23) |
| T3 | frontend | Test de renovación (S3) | `frontend/src/lib/api.test.ts` | T1 | Sin cookie de acceso y con refresh válido, la llamada se reintenta y responde | pending |
| T4 | docs | `security.md` §9 | `docs/specs/security.md` | T1, T2 | Texto alineado con la opción elegida | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `uv run pytest -q`, e2e y `npm test` verdes.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #116.

## Preguntas abiertas

- P23: ¿el logout corta el acceso al instante o alcanza con que el token venza en 15 minutos?

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 13 de Gaspar.
