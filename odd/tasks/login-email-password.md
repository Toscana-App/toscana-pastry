# Login con email+password (UI) + lockout por fuerza bruta

Estado: **propuesto — pendiente de aprobación de Gaspar**. Rama `feature/login-email-password` (sobre `main`; BE+FE en un solo PR monorepo).

Objetivo: completar la vía de login que quedó sin UI — form email+contraseña en /login para todos los ambientes, hint genérico de error, y lockout de cuenta por fuerza bruta (10 intentos fallidos → bloqueo de 1 h).
Branch: `feature/login-email-password`. Delivery: ask-on-risk. Runners: `uv run pytest -q` + `npx vitest run`.
Capas: backend + frontend. Esfuerzo: M.

## Historia

COMO clienta que me registré con email y contraseña
QUIERO poder iniciar sesión con esos datos, saber cuándo me equivoco, y cuánto debo esperar si insisto
PARA tener una vía de login legítima sin depender de Google, y para que el lockout no me deje afuera sin aviso.

## Fuente de verdad

- Aprobación de Gaspar (2026-12-16): login por email+password en la UI, hint de error genérico, 10 intentos incorrectos → bloqueo de 1 hora del usuario.
- **Gap constatado (2026-12-16)**: `POST /auth/login` con password ya existe y corre en todos los ambientes (D4 de `odd/tasks/auth-email-password.md`), pero la UI de /login solo expone Google SSO + el bootstrap dev sin password. `authService` no tiene método de password. El desc de GS-06 planeaba "Form email+password en /login" — nunca se implementó.
- `odd/tasks/auth-email-password.md` D4 (contrato 401 genérico + DUMMY_HASH) y D8 (limiter 5/300 s por `email|ip` — **este odd lo reemplaza**).
- `docs/specs/security.md` §11 (rate limiting) + criterio anti-enumeración (401/400 genéricos).
- Código verificado en `origin/main` (post-merge de #170/#171):
  - `api/v1/auth/router.py`: handler `login` — con password → `AuthenticateWithPassword`; `login_failure_limiter = SlidingWindowRateLimiter(5, 300)` por `email|ip`, incrementado solo en fallo, 429 + `Retry-After`.
  - `api/v1/rate_limit.py`: `SlidingWindowRateLimiter` in-memory (patrón; el lockout necesita estado de cuenta con expiración, no ventana deslizante).
  - `core/config.py`: patrón de settings con default env-overridable.
  - `frontend/src/components/auth/LoginForm.tsx`: card centrada (maxW 400px), botón GSI, bootstrap dev email-only gated por `NODE_ENV !== "production"` (prop `devEmailLogin`), post-login vía `resolvePostLoginRoute` por rol.
  - `frontend/src/services/authService.ts`: `loginWithEmail` (bootstrap dev, solo `{email}`) — **sin** método con password.
  - `frontend/src/components/auth/RegistrationForm.tsx`: patrón de inputs (Chakra `Field.Root` + `Input`, estado plano React, sin zod, sin toggle de visibilidad) — referencia de UI.

## Decisiones

- **D1. UI /login (todos los ambientes)**: la card existente gana la sección "o con email y contraseña": input email + input password (mismo patrón Chakra que /registro) + CTA "Ingresar". Orden dentro de la card: heading → Google → separator → form email/password → bootstrap dev (solo dev, intacto y no tocado). Éxito → mismo post-login que Google (`resolvePostLoginRoute` por rol). Loading: botón disabled + "Ingresando…".
- **D2. Service**: `authService.loginWithPassword(email, password)` → `POST /auth/login` `{email, password}`. `loginWithEmail` (bootstrap dev) se conserva sin cambios.
- **D3. Hint de error (401)**: alerta genérica **idéntica** en todo fallo de verificación: "Email o contraseña incorrectos." — misma para email inexistente / password mal / cuenta solo-Google (anti-enumeración; el contrato 401 del backend ya es así — D4 auth-email-password). Sin hints por campo.
- **D4. Lockout de cuenta (reemplaza D8 de auth-email-password)**: estado por `email.strip().lower()` (por usuario, **no por IP** — el atacante no necesita la IP de la víctima para bloquearla; el límite global 30/120 s por IP del router sigue cubriendo el barrido cross-account):
  - Estado por email: `failures: int` + `locked_until: datetime | None`.
  - Fallo de verificación → `failures += 1`; si `failures >= LOGIN_MAX_FAILURES` (10) → `locked_until = now + LOGIN_LOCKOUT_SECONDS` (3600), `failures = 0`.
  - Request con `locked_until > now` → 429 **inmediato** (sin verificar argon2id — la espera ES el lockout; sin timing leak).
  - Éxito de login → `failures = 0`, `locked_until = None` (resetea).
  - Expiración implícita (check en cada request; sin cron ni limpieza aparte).
  - **La décima fallida ya responde 429** (el usuario queda notificado del bloqueo) con `Retry-After` en segundos restantes exactos.
  - El bootstrap dev (sin password) no cuenta fallos.
  - `login_failure_limiter` (5/300 s por `email|ip`) se **elimina** — lo reemplaza el lockout de cuenta.
- **D5. Contrato 429 (lockout)**: `detail: "Demasiados intentos fallidos. Tu cuenta quedó bloqueada temporalmente."` + header `Retry-After: <segundos restantes>`. El 429 del límite global por IP conserva su mensaje actual. La FE no distingue el origen: siempre usa `Retry-After`.
- **D6. FE countdown**: en 429 → alerta "Demasiados intentos fallidos. Volvé a intentar en {mm:ss}" + botón disabled; el countdown corre en cliente a partir de `Retry-After`; al llegar a 0 → habilitar. El servidor es la fuente de verdad: si vuelve a 429, el countdown se reinicia con el nuevo header.
- **D7. Config**: `LOGIN_MAX_FAILURES = 10` y `LOGIN_LOCKOUT_SECONDS = 3600` en `core/config.py` (env-overridable, mismo patrón que los existentes).
- **D8. Estado in-memory (v1)**: el lockout vive en memoria del proceso (mismo criterio que los limiters actuales). **Deuda declarada**: un restart/redeploy resetea lockouts activos (fail-open); persistencia (tabla `login_lockouts` o Redis) queda fuera de este PR.
- **D9. Logs**: `logger.warning` en cada fallo de verificación (email + IP) y en cada inicio de lockout / 429 por lockout (email + IP + segundos restantes). Nunca password, ni hash, ni token.

## Specs (fan-out)

- S1. `p01_auth.md`: UC-08 (login con email+password en la UI, todos los ambientes) + RF de lockout (10 fallos → 1 h, por cuenta) + UI de /login (card con Google + form).
- S2. `api_endpoints.md`: tabla de rate limits — reemplaza la fila "5/300 s por email|ip" por "10 fallos → 1 h por email (lockout de cuenta)" + nota del 429/Retry-After.
- S3. `security.md` §11: misma fila + criterio lockout por cuenta vs por IP.
- S4. Kanvas: GS-08 (BE) + GS-09 (FE) en `proposed` (Gaspar aprueba en el navegador; un agente no aprueba propuestas).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T0 | docs | ODD + kanvas GS-08/09 | `odd/tasks/login-email-password.md`, `kanvas.json` | — | ODD publicado; tareas en el board (proposed, Gaspar aprueba en navegador) | done |
| T1 | docs | Fan-out de specs S1–S3 | `docs/specs/p01_auth.md`, `api_endpoints.md`, `security.md` | T0 | Specs consistentes con las Decisiones | pending |
| T2 | backend | Lockout de cuenta en dominio puro (estado + transiciones) + config | `domain/auth/lockout.py` (nuevo), `core/config.py` | T1 | Unit con fake clock: 9 fallos ok / 10.º bloquea / éxito resetea / expiración desbloquea | pending |
| T3 | backend | Integrar en `/auth/login` + reemplazar limiter + contrato 429 + logs | `api/v1/auth/router.py`, `api/v1/rate_limit.py`, tests de integración | T2 | 10×401 → 429 con `Retry-After: 3600`; 11.º 429 aún con password correcta; tras expiración → 401 de nuevo; éxito entre fallos resetea | pending |
| T4 | frontend | `loginWithPassword` en service + tests | `frontend/src/services/authService.ts` (+test) | T1 | Payload `{email, password}`; 401/429 propagan `ApiError` con `Retry-After` disponible | pending |
| T5 | frontend | Form email+password en LoginForm + hint + countdown + tests | `frontend/src/components/auth/LoginForm.tsx` (+test) | T4 | 401 → hint genérico idéntico; 429 → countdown + botón disabled hasta expirar; 200 → post-login por rol; labels/aria correctos | pending |
| T6 | frontend | Verificación completa | — | T5 | `npx tsc --noEmit` + `npx vitest run` + `npx next build` verdes | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` verde (sin fallos nuevos; baseline main: 2 order-window preexistentes).
- [ ] `npx tsc --noEmit` + `npx vitest run` + `npx next build` verdes.
- [ ] 401/429 genéricos (sin revelar existencia ni distinguir causa); sin password en logs.
- [ ] Log actualizado + kanvas note.
- [ ] PR abierto (no draft), CI verde. El merge lo hace Gaspar.

## Dependencias

- Sobre `main` con #170/#171 ya mergeados (login password en backend, zxcvbn, recuperación completa).
- **Un solo PR monorepo (BE+FE)**: evita el stack apilado que costó conflictos de kanvas en el ciclo #170/#171.
- Sin migraciones (estado in-memory, D8).

## Log

- 2026-12-16: Gaspar define el scope: login email+password en la UI, hint de error al fallar, 10 intentos incorrectos → bloqueo de 1 h. ODD escrito, pendiente de aprobación.
- 2026-12-16: T0 done — ODD publicado + kanvas GS-08 (BE lockout) / GS-09 (FE UI) en `proposed`.
