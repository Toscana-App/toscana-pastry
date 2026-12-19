# US-BAJA-03 — El usuario recupera su cuenta antes de la baja

Objetivo: que quien pidió la baja y vuelve a entrar mientras la solicitud sigue `pending` pueda elegir entre recuperar la cuenta o seguir con la eliminación. Corresponde a la US de producto **US-BAJA-03**.
Branch: sugerida `feat/us-baja-03-recuperar-cuenta`, **sobre `main` con US-BAJA-02 mergeada**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + api) + frontend. Esfuerzo: M.

## Historia

COMO usuario que pidió la baja
QUIERO poder arrepentirme antes de que se ejecute
PARA recuperar mi cuenta si fue un error, un apuro o si alguien la pidió sin que yo quisiera.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/AaKC3FDixoCFJ2q3MLXeTg (sección 6 "Login y recuperación", 5 fila `restore`, 8, 9 y 14 "US-BAJA-03").
- **Diseño UI/UX:** https://claude.ai/artifact/7dmw2PanyfFRkFMj8h34Cv (Pantalla 3b).
- US de producto: https://claude.ai/artifact/SfYu8NPwwouC2kBWreD9yX (US-BAJA-03, casos T11, T12, T20, T24).
- Decisión de Gaspar (2026-12-19): D5 re-registro permitido como cuenta nueva (aplica después de completar, US-BAJA-04).
- Código verificado en `main` (2d9243d):
  - `backend/src/api/v1/auth/cookies.py`: `auth_token`, `refresh_token` (path `/api/v1/auth`), `google_preauth`; flags `HttpOnly`, `Secure`, `SameSite=strict`.
  - `backend/src/domain/auth/logic.py`: emisión y decodificación de JWT.
  - `backend/src/api/v1/auth/router.py` `logout`: `end_session` + `clear_session_cookies`.
  - `frontend/src/components/auth/LoginForm.tsx` (358 líneas): ramifica por `detail.state` en los 409 de Google.

## Specs

- S1. Cookie de recuperación `account_restore`: JWT firmado con claims `purpose=account_restore`, `sub=user_id`, `request_id`; vida ~10 min (constante con nombre); `HttpOnly`, `Secure`, `SameSite=Strict`, `path=/api/v1/account`. Se setea en el 409 `deletion_pending` de los tres caminos de login (US-BAJA-02 T7).
- S2. `POST /api/v1/account/deletion-request/restore`: verifica la cookie (firma, `purpose`, vencimiento), llama `set_rls_context` después de verificar identidad y antes de leer la solicitud, y en **un commit** con `SELECT ... FOR UPDATE`: solicitud `pending → cancelled`, `users.status = active`, evento `cancelled`. Después emite sesión nueva (`start_session`) y borra la cookie de recuperación. 200; 401 sin cookie válida; 409 si la solicitud ya no está `pending`. Rate limit 3/h. Se puede recuperar mientras la solicitud esté `pending`, aunque haya pasado `recoverable_until`.
- S3. `POST /auth/logout` también borra `account_restore` ("Seguir con la eliminación").
- S4. Front (Pantalla 3b): `LoginForm` chequea `code === "deletion_pending"` **antes** de la rama vieja de `detail.state`, para contraseña y Google, y muestra "Tu cuenta está por eliminarse" con `requested_at` y `due_at`; "Recuperar mi cuenta" (brand sólido) y "Seguir con la eliminación" (outline, mismo tamaño). Recuperar → toast "¡Listo! Recuperaste tu cuenta." y redirección a la página a la que iba (`from`). Seguir → `POST /auth/logout` e inicio público sin toast. Foco al h1 al montar; mientras recupera, loading en un botón y el otro deshabilitado.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | domain | Token de recuperación (S1) | `backend/src/domain/auth/logic.py` (o `domain/auth/account_restore.py` nuevo), `backend/tests/unit/domain/test_auth_logic.py` | US-BAJA-02 | Unit: emite y valida; rechaza vencido, firma inválida, `purpose` distinto y un access token normal usado como cookie de recuperación | pending |
| T2 | api | Cookie en el 409 `deletion_pending` (S1) | `backend/src/api/v1/auth/cookies.py`, `backend/src/api/v1/auth/router.py`, `backend/src/api/v1/auth/google.py`, tests de login de US-BAJA-02 T7 | T1 | Integración: los tres caminos de login con cuenta `deactivated` devuelven `Set-Cookie: account_restore` con path `/api/v1/account`, `HttpOnly`, `Secure`, `SameSite=Strict`; siguen sin cookies de sesión | pending |
| T3 | data | `restore` en un commit (S2) | `backend/src/data/repositories/sql_account_deletion_repository.py`, puerto en `backend/src/domain/account_deletion.py`, `backend/tests/integration/data/test_account_deletion_repository.py` | US-BAJA-02 T4 | Integración: `pending` → `cancelled` + `active` + evento `cancelled` (sin email ni nombre); `completed` o `cancelled` → error de dominio y nada cambia; recuperar y completar en paralelo → uno gana y el otro recibe error (FOR UPDATE) | pending |
| T4 | api | `POST /account/deletion-request/restore` (S2) | `backend/src/api/v1/account_deletion/router.py`, `schemas.py`, `backend/tests/integration/api/test_account_deletion_api.py` | T2, T3 | Integración (T11): con cookie válida → 200, cookies de sesión nuevas, `account_restore` borrada, `/profile` vuelve a 200; sin cookie o vencida → 401; solicitud ya `completed` → 409 (T12 del lado de la API); cuarto intento en una hora → 429 | pending |
| T5 | api | Logout borra la cookie de recuperación (S3) | `backend/src/api/v1/auth/router.py`, `backend/src/api/v1/auth/cookies.py`, `backend/tests/integration/api/test_auth_api.py` | T2 | Integración: `POST /auth/logout` con `account_restore` → `Set-Cookie` que la borra; sin ella, igual que hoy | pending |
| T6 | frontend | Servicio de recuperación y logout | `frontend/src/services/accountDeletionService.ts` (+ test), `frontend/src/types/accountDeletion.ts` | T4 | Vitest: `restoreAccount()` y el logout existente pegan a las rutas correctas; 409 se mapea a un error tipado | pending |
| T7 | frontend | Pantalla 3b en el login (S4) | `frontend/src/components/auth/LoginForm.tsx` (+ test), `frontend/src/components/auth/AccountDeletionPending.tsx` (+ test, nuevos) | T6 | Vitest (T20): un 409 con `code: "deletion_pending"` desde contraseña y desde Google muestra la pantalla con las dos fechas; los 409 viejos (`link_pending`, `no_account`) siguen igual; Recuperar → toast y `router.replace(from)`; Seguir → logout y `/`; foco en el h1; botones de 44 px | pending |
| T8 | e2e | Caso API pedir → entrar → recuperar → pedir | `backend/e2e/cases.py` | T4 | `python backend/e2e/run.py` verde con el caso nuevo; cada paso deja su evento (`requested`, `cancelled`, `requested`) | pending |

## DoD

- [ ] TDD por tarea.
- [ ] Backend y frontend verdes como en US-BAJA-02.
- [ ] La cookie de recuperación nunca sirve como sesión (test de T1 y T4).
- [ ] Textos iguales a los del diseño.
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por US-BAJA-02** (login 409 y repositorio).
- `LoginForm.tsx` y `lib/api.ts`: #136, #172 y #114 los tocan; ir después de ellos.
- **Sale a producción junto con US-BAJA-02** (PB1, cerrada por Gaspar el 2026-12-19).

## Preguntas abiertas

- Ninguna propia.

## Log

- L1 (2026-12-19): backlog creado por el Scrum Master desde la arquitectura y el diseño, contra `main` 2d9243d.
- L2 (2026-12-19): Gaspar aprobó las recomendaciones ("Sí, todo como recomendás", 04:01 UTC). PB1 cerrada: sale a producción junto con US-BAJA-02.
