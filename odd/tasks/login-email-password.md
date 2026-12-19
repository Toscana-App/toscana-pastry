# Login con email+password (UI) + lockout por fuerza bruta

Estado: **aprobado — PR #172 abierto, CI verde, merge pendiente de Gaspar** (Gaspar 2026-12-17, chat: "aprobado, comenza"; registrado por note en GS-08/09). Refinado 2026-12-16 tras auditoría senior-backend contra `fastapi/full-stack-fastapi-template` @ `a79cf1c`. Rama `feature/login-email-password` (sobre `main`; BE+FE en un solo PR monorepo).

Objetivo: completar la vía de login que quedó sin UI — form email+contraseña en /login para todos los ambientes, hint genérico de error, y lockout de cuenta por fuerza bruta (10 intentos fallidos → bloqueo de 1 h).
Branch: `feature/login-email-password`. Delivery: ask-on-risk. Runners: `uv run pytest -q` + `npx vitest run`.
Capas: backend + frontend. Esfuerzo: M.

## Historia

COMO clienta que me registré con email y contraseña
QUIERO poder iniciar sesión con esos datos, saber cuándo me equivoco, y cuánto debo esperar si insisto
PARA tener una vía de login legítima sin depender de Google, y para que el lockout no me deje afuera sin aviso.

## Fuente de verdad

- Aprobación de Gaspar (2026-12-16): login por email+password en la UI, hint de error genérico, 10 intentos incorrectos → bloqueo de 1 hora del usuario.
- **Template de referencia (2026-12-16)**: `github.com/fastapi/full-stack-fastapi-template` @ `a79cf1c` — la guía de arquitectura y diseño para este trabajo (ver sección "Referencia").
- **Gap constatado (2026-12-16)**: `POST /auth/login` con password ya existe y corre en todos los ambientes (D4 de `odd/tasks/auth-email-password.md`), pero la UI de /login solo expone Google SSO + el bootstrap dev sin password. `authService` no tiene método de password.
- `odd/tasks/auth-email-password.md` D4 (contrato 401 genérico + DUMMY_HASH) y D8 (limiter 5/300 s por `email|ip` — **este odd lo reemplaza**).
- `docs/specs/security.md` §11 (rate limiting) + criterio anti-enumeración (401/400 genéricos).
- Código verificado en `origin/main` (post-merge de #170/#171): `api/v1/auth/router.py`, `api/v1/rate_limit.py`, `core/config.py`, `components/auth/LoginForm.tsx`, `services/authService.ts`.

## Referencia: `fastapi/full-stack-fastapi-template` (a79cf1c)

Verificado en clon local (2026-12-16). Lo que guía el diseño:

**Backend** (capas planas: `models.py` → `crud.py` → `core/` → `api/routes` + `api/deps.py`):
- Login OAuth2 form (`/login/access-token`): `crud.authenticate` con `DUMMY_HASH` anti-timing (crud.py:45-57), 400 genérico "Incorrect email or password" (login.py:34), chequeo `is_active` (login.py:35-36).
- Hashing: pwdlib argon2→bcrypt con `verify_and_update` (rehash transparente al login) — mismo criterio que nuestro `domain/auth/passwords.py`.
- Sesión: JWT HS256 único (Bearer, `sub`+`exp`), sin refresh; guards `SECRET_KEY` default en config.
- Recovery: token = JWT firmado con `SECRET_KEY` (TTL 48 h), respuesta siempre idéntica (anti-enumeración); reset sin revocación de sesiones.
- Errores: `HTTPException` con `detail` plano (string o lista de validación); sin rate limiting ni lockout en absoluto.

**Frontend** (SPA Vite + React, no Next.js):
- TanStack Router (guards `beforeLoad`: autenticada → redirect) + React Query (`useMutation` por flujo).
- Cliente de API **generado** (hey-api/openapi-ts, `throwOnError: true`); token en `localStorage`.
- Form: react-hook-form + **zod** (`zodResolver`) con mensajes de validación por campo; `LoadingButton` (isPending → doble submit bloqueado); toasts `sonner` vía `handleError` que extrae `response.data.detail` (string o primer `.msg` de la lista FastAPI); `react-error-boundary` global.

**Aplicado a este diseño:**
- Adoptamos del template: doble-submit bloqueado (ya presente), validación por campo, el error genérico del servidor como fuente única del hint, y el chequeo de `is_active` **como deuda declarada** (GS-10).
- Toscana ya supera al template (no se toca): cookies `httpOnly` + refresh rotation vs Bearer/localStorage; token de reset opaco SHA-256 en DB (1 h, un solo uso) vs JWT 48 h sin revocación; anti-enumeración 202 en recovery; rate limiting (inexistente en el template); zxcvbn en dos capas.
- No adoptamos: localStorage para tokens, token de reset JWT con `SECRET_KEY`, SPA Vite (toscana es Next.js), cliente generado (toscana usa `api.ts` + `authService` a mano, patrón estable y testeado).

## Requisitos funcionales (RF)

Numeración continua de `docs/specs/p01_auth.md` (fan-out S1 los incorpora; **RF-P1-20 reemplaza a RF-P1-18**):

- **RF-P1-20** (reemplaza RF-P1-18): Lockout de cuenta por fuerza bruta — 10 verificaciones fallidas de `POST /auth/login` por **email normalizado** (no por IP) → bloqueo de la cuenta por 3600 s. Estado `{failures, locked_until}` por email; éxito de login resetea; expiración implícita (comparación por request, sin cron). La 10.ª fallida ya responde 429 (el usuario queda notificado). Cuentan los fallos por email+password (incluida cuenta solo-Google: 401 genérico igual); **no** cuentan: bootstrap dev (sin password, `NODE_ENV !== production`) ni el sign-in de Google (`/auth/google/signin` no pasa por el lockout). (UC-09)
- **RF-P1-21**: Contrato 429 de lockout — `detail: "Demasiados intentos fallidos. Tu cuenta quedó bloqueada temporalmente."` + header `Retry-After` en segundos restantes exactos. El 429 del límite global por IP (30/120 s de `/auth/*`) **también emite `Retry-After`** (nuevo; hoy no lo emite). (UC-09)
- **RF-P1-22**: UI de login — form email+contraseña en `/login` en **todos los ambientes**, bajo el botón Google (intacto) en la card existente; hint genérico idéntico "Email o contraseña incorrectos." ante cualquier 401; ante 429: countdown mm:ss + botón deshabilitado; 200 → post-login por rol (`resolvePostLoginRoute`). (UC-09)
- **RF-P1-23**: Configuración — `LOGIN_MAX_FAILURES` (10) y `LOGIN_LOCKOUT_SECONDS` (3600) en `core/config.py`, env-overridable (mismo patrón que los settings existentes).

## Requisitos no funcionales (RNF)

Numeración continua de `docs/specs/p01_auth.md`:

- **RNF-P1-09**: Rendimiento — el chequeo de lockout agrega < 1 ms al login (estado in-memory, cero round-trips a DB adicionales).
- **RNF-P1-10**: Multi-worker — el estado vive en memoria **por proceso**. El deploy actual corre uvicorn con 1 worker (default, sin flag de workers): válido. **Declarado**: con N workers el límite efectivo sería 10×N y los lockouts no se comparten (split-brain); la escala a multi-worker exige persistencia (tabla `login_lockouts` o Redis) — deuda fuera de este PR.
- **RNF-P1-11**: Reloj — `locked_until` en **UTC** (`datetime.now(UTC)`), comparación por request; sin cron ni limpieza aparte. Tests con fake clock que fijan este contrato.
- **RNF-P1-12**: Normalización — `normalize_email()` en dominio puro (`strip` + `casefold`) es la única fuente de normalización del lockout y del lookup de usuario; tests de bordes (mayúsculas, padding, acentos/unicode) y alineación con la comparación del repositorio.
- **RNF-P1-13**: Observabilidad — `logger.warning` al iniciar un lockout y en cada 429 por lockout (email + IP + segundos restantes); nunca password, hash ni token. **Deuda declarada**: métrica/alerta de picos de lockout (fuera del PR).
- **RNF-P1-14**: FE — el countdown sobrevive a reload de página (persistencia en `sessionStorage` por email; nunca `localStorage` — RNF-P1-03 de la spec); un nuevo 429 reinicia el countdown con el header (el servidor es la fuente de verdad).
- **RNF-P1-15**: Compatibilidad — sin cambios de contrato API fuera de los 429 descritos; el límite global 30/120 s por IP se conserva; los tests del limiter 5/300 s se eliminan/actualizan junto con él.

## Decisiones

- **D1. UI /login (todos los ambientes)**: la card existente gana la sección "o con email y contraseña": input email + input password (mismo patrón Chakra que /registro) + CTA "Ingresar". Orden: heading → Google → separator → form email/password → bootstrap dev (solo dev, intacto). Éxito → post-login por rol. Loading: botón disabled + "Ingresando…".
- **D2. Service**: `authService.loginWithPassword(email, password)` → `POST /auth/login` `{email, password}`. `loginWithEmail` (bootstrap dev) se conserva.
- **D3. Hint de error (401)**: alerta genérica **idéntica** en todo fallo de verificación: "Email o contraseña incorrectos." — misma para email inexistente / password mal / cuenta solo-Google (anti-enumeración; el contrato 401 del backend ya es así). Sin hints por campo.
- **D4. Lockout de cuenta (reemplaza D8 de auth-email-password)**: estado por `normalize_email()` (RF-P1-20/RNF-P1-12; por usuario, **no por IP** — un ataque multi-IP no bloquea a la víctima; el límite global 30/120 s por IP sigue cubriendo el barrido cross-account):
  - Estado por email: `failures: int` + `locked_until: datetime | None` (UTC).
  - Fallo de verificación → `failures += 1`; si `failures >= LOGIN_MAX_FAILURES` (10) → `locked_until = now + LOGIN_LOCKOUT_SECONDS` (3600), `failures = 0`.
  - Request con `locked_until > now` → 429 **inmediato** (sin verificar argon2id — la espera ES el lockout; sin timing leak).
  - Éxito de login → `failures = 0`, `locked_until = None`.
  - Expiración implícita (check por request; sin cron).
  - **La décima fallida ya responde 429** con `Retry-After` en segundos exactos.
  - Alcance del conteo: RF-P1-23 (Google no pasa por el lockout; bootstrap dev no cuenta).
  - `login_failure_limiter` (5/300 s por `email|ip`) se **elimina** — lo reemplaza el lockout de cuenta.
- **D5. Contrato 429 (lockout)**: ver RF-P1-21. La FE no distingue el origen del 429: siempre usa `Retry-After`.
- **D6. FE countdown**: en 429 → alerta "Demasiados intentos fallidos. Volvé a intentar en {mm:ss}" + botón disabled; countdown en cliente a partir de `Retry-After`; al llegar a 0 → habilitar. **Persistencia: `sessionStorage` por email (sobrevive a reload)**; nuevo 429 reinicia con el header (servidor = fuente de verdad). Tabs nuevos: el form parte habilitado; el primer 429 restaura el estado (comportamiento aceptado, documentado aquí).
- **D7. Config**: `LOGIN_MAX_FAILURES = 10` y `LOGIN_LOCKOUT_SECONDS = 3600` en `core/config.py` (env-overridable).
- **D8. Estado in-memory (v1)**: en memoria del proceso (mismo criterio que los limiters actuales). **Deuda declarada** (RNF-P1-10): restart/redeploy resetea lockouts activos (fail-open) y multi-worker no comparte estado; el deploy actual es single-worker (uvicorn default). Persistencia queda fuera del PR.
- **D9. Logs**: `logger.warning` en cada inicio de lockout y en cada 429 por lockout (email + IP + segundos restantes). Nunca password, ni hash, ni token.
- **D10. Sin email de aviso al iniciar el lockout (riesgo aceptado)**: el aviso al usuario llega por la UI (429 + countdown) en el intento que cae; un email de "tu cuenta se bloqueó" confirmaría existencia de cuentas al atacante (contradice la política anti-enumeración) y el template no lo tiene. Riesgo restante —lockdown de una cuenta conocida sin aviso fuera de la UI— se documenta en `security.md` §11; la notificación queda como deuda (GS-11).
- **D11. `LoginRequest.password` conserva `max_length=128` (intencional)**: la validación real (8..72) vive en el dominio; un password de 73+ chars responde **401 genérico**, nunca 422 (mantiene la invariant de que todo fallo de login es 401 — `schemas.py:8-10`). No se alinea a 72.
- **D12. `Retry-After` en el 429 global (nuevo)**: el `dependency()` de `SlidingWindowRateLimiter` emite `Retry-After` (segundos hasta que salga el hit más antiguo de la ventana) — hoy no lo emite y la FE lo asume.

## Auditoría senior-backend (2026-12-16)

Veredicto: **aprobar con cambios** — cerrado en este documento.

| ID | Sev | Hallazgo | Dictamen |
|----|-----|----------|----------|
| F1 | media | 429 global sin `Retry-After`, la FE lo asume | **Adoptado** → RF-P1-21 + D12 + T3/T5 |
| F2 | media | Deuda multi-worker no declarada (10×N con N workers) | **Adoptado** → RNF-P1-10 + D8 (single-worker confirmado: sin flag de workers en el deploy) |
| F3 | media | `ApiError` no expone headers → `Retry-After` inaccesible | **Adoptado** → T4 (extender `ApiError` con `retryAfter`) |
| F4 | media | Lockout sin canal de aviso (email) | **Riesgo aceptado** → D10 + security.md §11 + deuda GS-11 |
| F5 | media | Sin `is_active`/desactivación de cuentas (el template la tiene) | **Deuda** → GS-10 (proposed) |
| F6 | baja | IP por `request.client.host` sin proxy-headers | Fuera de alcance: el lockout es por email; afecta solo al límite global preexistente. Nota en security.md §11. |
| F7 | baja | `max_age` de la access cookie = TTL del refresh (7 d) vs JWT 15 min | Preexistente y tolerable (FE refresca en silencio; servidor rechaza). Fuera de este PR. |
| F8 | baja | Normalización `strip().lower()` sin tests de bordes | **Adoptado** → RNF-P1-12 + T2 (`normalize_email()` dominio puro) |
| F9 | baja | Countdown por mount: reload/segunda tab pierden el estado | **Adoptado** → RNF-P1-14 + D6 (`sessionStorage`) |
| F10 | baja | `max_length=128` vs 72 del dominio | **Rechazado (intencional)** → D11: todo fallo de login es 401 |
| F11 | baja | Cuentas solo-Google / sign-in Google no spec-eados | **Adoptado** → RF-P1-23 + T3 |

## Specs (fan-out)

- S1. `p01_auth.md`: RF-P1-20..23 (reemplaza RF-P1-18) + RNF-P1-09..15 + tareas + estados de error en la sección UI.
- S2. `api_endpoints.md`: tabla de rate limits — "5/300 s por email|ip" → "10 fallos → 1 h por email (lockout de cuenta)"; nota 429 + `Retry-After` en ambos orígenes.
- S3. `security.md` §11: lockout por cuenta vs por IP; riesgos aceptados (sin email de aviso — D10, single-worker — RNF-P1-10, IP tras proxy — F6).
- S4. Kanvas: GS-08 (BE) + GS-09 (FE) en `proposed` (Gaspar aprueba en el navegador) + GS-10 (deuda `is_active`) + GS-11 (deuda aviso de lockout).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T0 | docs | ODD + kanvas GS-08/09 | `odd/tasks/login-email-password.md`, `kanvas.json` | — | ODD publicado; tareas en el board (proposed, Gaspar aprueba en navegador) | done |
| T1 | docs | ODD refinado (RF/RNF + auditoría) + fan-out S1–S3 + deudas GS-10/11 | `odd/tasks/login-email-password.md`, `docs/specs/*`, `kanvas.json` | T0 | ODD con RF-P1-20..23 / RNF-P1-09..15 y dictamen de auditoría; specs consistentes | done |
| T2 | backend | Lockout de cuenta en dominio puro (estado + transiciones + `normalize_email()`) + config | `domain/auth/lockout.py` (nuevo), `core/config.py` | T1 | Unit con fake clock: 9 fallos ok / 10.º bloquea / éxito resetea / expiración desbloquea; normalización casefold/unicode/padding; UTC | done |
| T3 | backend | Integrar en `/auth/login` + reemplazar limiter + contratos 429 + logs | `api/v1/auth/router.py`, `api/v1/rate_limit.py`, tests de integración | T2 | 10×401 → 429 con `Retry-After: 3600`; 11.º 429 aún con password correcta; tras expiración → 401; éxito entre fallos resetea; cuenta solo-Google acumula fallos; bootstrap dev y `/auth/google/signin` no cuentan; 429 global emite `Retry-After`; tests del limiter 5/300 eliminados/actualizados | done |
| T4 | frontend | `loginWithPassword` en service + `ApiError.retryAfter` + tests | `frontend/src/services/authService.ts`, `frontend/src/lib/api.ts` (+tests) | T1 | Payload `{email, password}`; 401/429 propagan `ApiError` con `retryAfter` (desde el header `Retry-After`) | done |
| T5 | frontend | Form email+password en LoginForm + hint + countdown + `sessionStorage` + tests | `frontend/src/components/auth/LoginForm.tsx` (+test) | T4 | 401 → hint genérico idéntico; 429 → countdown + botón disabled hasta expirar (sobrevive a reload); 200 → post-login por rol; doble submit bloqueado; labels/aria correctos | done |
| T6 | frontend | Verificación completa | — | T5 | `npx tsc --noEmit` + `npx vitest run` + `npx next build` verdes | done |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` verde (sin fallos nuevos; baseline main: 2 order-window preexistentes).
- [ ] `npx tsc --noEmit` + `npx vitest run` + `npx next build` verdes.
- [ ] 401/429 genéricos (sin revelar existencia ni distinguir causa); sin password en logs.
- [ ] Deudas declaradas en el board: GS-10 (`is_active`), GS-11 (aviso de lockout).
- [ ] Log actualizado + kanvas note.
- [ ] PR abierto (no draft), CI verde. El merge lo hace Gaspar.

## Dependencias

- Sobre `main` con #170/#171 ya mergeados (login password en backend, zxcvbn, recuperación completa).
- **Un solo PR monorepo (BE+FE)**: evita el stack apilado que costó conflictos de kanvas en el ciclo #170/#171.
- Sin migraciones (estado in-memory, D8).

## Log

- 2026-12-16: Gaspar define el scope: login email+password en la UI, hint de error al fallar, 10 intentos incorrectos → bloqueo de 1 h. ODD escrito, pendiente de aprobación.
- 2026-12-16: T0 done — ODD publicado + kanvas GS-08 (BE lockout) / GS-09 (FE UI) en `proposed`.
- 2026-12-16: Gaspar fija el template de referencia: `fastapi/full-stack-fastapi-template`. Verificado (clon @ `a79cf1c`): BE (capas planas, JWT único, pwdlib rehash, recovery JWT 48 h, sin rate limiting) y FE (TanStack Router/Query, cliente generado, zod+RHF, toasts `handleError`). Auditoría senior-backend: 11 hallazgos, veredicto **aprobar con cambios** (F1–F3 adoptados, F4 riesgo aceptado, F5 deuda, F8–F9 adoptados, F10 rechazado-intencional, F11 adoptado). ODD refinado con RF-P1-20..23 + RNF-P1-09..15.
- 2026-12-17: T1 done — fan-out S1–S3 aplicado (`p01_auth.md` RF-P1-20..23/RNF-P1-09..15/tareas/UI, `api_endpoints.md` tablas, `security.md` §11 riesgos aceptados); deudas GS-10/11 en el board; aprobación de Gaspar registrada por note en GS-08/09 (chat: "aprobado, comenza"). RF alineados 20..23 (alcance fusionado al 20).
- 2026-12-17: T2 done — `domain/auth/lockout.py` (`AccountLockout` + `normalize_email()`, reloj inyectable, UTC) + `LOGIN_MAX_FAILURES`/`LOGIN_LOCKOUT_SECONDS` en settings; 11 unit tests; regresión BE 1449 passed.
- 2026-12-17: T3 done — `/auth/login` usa `account_lockout` (reemplaza el limiter 5/300 por email|ip): check→429 sin argon2id (sin timing leak), 10.ª fallida ya 429, éxito resetea; `Retry-After` en el 429 de lockout y del límite global 30/120 s (F1); `logger.warning` sin secretos. 7 tests de integración + 1 unit de dependency; regresión BE 2666 passed (2 fallos preexistentes de order-window en main).
- 2026-12-17: T4 done — `ApiError.retryAfter` + `parseRetryAfter()` (apiFetch/apiFetchText) + `authService.loginWithPassword`; 15 tests + tsc verde.
- 2026-12-17: T5 done — form email+password en `LoginForm.tsx` (todos los ambientes, bajo Google, bootstrap dev intacto): hint 401 genérico, countdown 429 desde `Retry-After` persistido en `sessionStorage` por email (sobrevive a reload), CTA disabled (lockout/submit), ref síncrona contra doble submit, post-login por rol. 25 tests LoginForm.
- 2026-12-17: T6 done — verificación completa verde: `vitest run` 105 archivos / 971 tests, `tsc --noEmit`, `next build`. Kanvas GS-08/09 con note de implementación; PR T7 por abrir.
- 2026-12-17: T7 done — PR #172 abierto (BE+FE monorepo). CI: primer run con FE fallando en lint (`react-hooks/set-state-in-effect` en el efecto de re-lectura de sessionStorage) → fix `d741181` (seed del lockout como derivación del `onChange` del email) → **CI verde completo** (Backend 5m03s, Lighthouse 1m32s, FE 2m25s). Merge pendiente de Gaspar.
- 2026-12-19: Revisión de code-reviewer (5 problemas, Gaspar: "Sí, pasáselos"). Rama actualizada con `main` (#176). Cambios, cada uno con test en rojo primero: (1) carrera — `AccountLockout.begin` chequea y cuenta en un paso sin `await`; los intentos en vuelo ocupan cupo y un error sin veredicto libera el suyo (`abandon`); (2) memoria — ventana de fallos de 1 h, se borran entradas vencidas/inactivas/exitosas y tope `LOGIN_LOCKOUT_MAX_ENTRIES` (10 000) con desalojo LRU; (3) bloqueo contra el dueño — cookie firmada `login_device` (OWASP device cookies, `LOGIN_DEVICE_TRUST_DAYS` 90): un navegador donde el dueño ya entró tiene su propio cupo; los clientes desconocidos comparten un cupo por email aunque cambien de IP (RF-P1-24); (4) reset de contraseña borra todos los bloqueos del email y confía en ese navegador (RF-P1-25); (5) `domain/auth/emails.normalize_email` (`strip`+`lower`) única normalización en registro, login, recuperación, Google, enlace y lockout. También: el 429 que dispara el bloqueo manda el tiempo real que falta y los fallos en vuelo ya no extienden el bloqueo. pytest 2854 passed, e2e 49/49.
- 2026-12-19: Segunda revisión de code-reviewer (Gaspar: "Sí, avanzá así"). Rama actualizada con `main` tras el merge de #116: el choque en `router.py` se resolvió quedándose con el lockout de #172 sin la rama sin contraseña. (1) El tope de entradas ya no desaloja bloqueos activos ni intentos en vuelo; si no hay nada desalojable, las claves nuevas sin cookie de confianza reciben 429 (las de confianza pueden pasar el tope: requieren un login real). (2) La cookie `login_device` va atada al hash de contraseña vigente: un reset invalida todas las emitidas antes. Tests en rojo primero.
