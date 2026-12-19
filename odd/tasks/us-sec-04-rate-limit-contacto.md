# US-SEC-04 — Rate limiting correcto y formulario de contacto

Estado: **hecho salvo T8** (rama `fix/us-sec-04-rate-limit-contacto`, PR #117): backend T1-T6 y frontend T7; T8 espera D1.

Objetivo: que el límite de pedidos no bloquee a todos los usuarios detrás de un proxy, que `/auth/me` no gaste el balde del login y que el formulario de contacto funcione y tenga freno anti-bot.
Branch: sugerida `fix/us-sec-04-rate-limit-contacto`, sobre `main` con PR #111 mergeado. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: backend + frontend + docs (un solo PR). Esfuerzo: M.

## Historia

COMO cliente o negocio que entra a la web de Toscana
QUIERO poder iniciar sesión y mandar una consulta aunque mucha gente use la web al mismo tiempo
PARA no quedar bloqueado por el tráfico de otros, mientras los bots siguen frenados.

## Fuente de verdad

- Diseño: G4 y US-SEC-04 (hallazgos #2, #23, #18, #19), sección Frontend "Honeypot". Decisiones D1 y D4. ADR propuesto 0006 (rate limiting en proceso).
- Doble check: "A ajustar" (faltan `X-RateLimit-*` y los límites de §11; hCaptcha diferido se aparta de §12; reestructurar el router; `leads/router.py` responde "Lead not found" en inglés).
- `docs/specs/security.md` §11 (límites: `GET /auth/google/nonce` 60/h por IP, `POST /auth/google/signin` 10/h por IP, `POST /contact` 5/h por IP; 429 con `Retry-After` y `X-RateLimit-*`) y §12 (hCaptcha y honeypot 202).
- Código verificado en `main`:
  - `backend/src/api/v1/rate_limit.py`: clave = `request.client.host`; sin purga de claves que no vuelven; 429 sin headers.
  - `backend/src/api/v1/auth/router.py:26-32`: `auth_limiter` (30 cada 120 s) como dependencia de todo el router `/auth`; `auth/google.py` importa la misma instancia.
  - `backend/src/api/v1/leads/dependencies.py`: `get_db()` sin `Depends` (devuelve un generator: `/api/v1/leads` da 500).
  - `backend/src/api/v1/leads/schemas.py`: `LeadCreateRequest` sin `extra="forbid"`, `email: str` (no `EmailStr`), sin campo honeypot.
  - Frontend: formulario en `frontend/src/components/contact/LeadForm.tsx` (página `src/app/contact/page.tsx`), `createLead` en `src/services/leadsService.ts`, `LeadCreatePayload` en `src/types/leads.ts`.
- PRs abiertos que tocan esta US:
  - **#111** (2026-12-12): purga del limitador (`_sweep_stale`, una vez por ventana). Cubre #23.
  - **#107** y **#108**: documentan el 429 sin `X-RateLimit-*` ni `Retry-After`, y #108 (`.claude/rules/api-design.md`) dice no agregar esos headers. Choca con §11 y con el doble check (P5).

## Specs

- S1. Clave del límite: usuario autenticado por id; anónimo por IP del cliente (la que deja uvicorn con `--proxy-headers`).
- S2. Limitador con reloj inyectable y tope de claves con desalojo de las más viejas; nunca rechaza por tope lleno. La purga periódica viene de PR #111.
- S3. Limitador estricto solo en `GET /auth/google/nonce` (60/h por IP) y `POST /auth/google/signin` (10/h por IP), como constantes. `/auth/me` y `/auth/refresh` salen de él.
- S4. `get_lead_repository(db = Depends(get_db))`.
- S5. `POST /leads`: 5/h por IP, honeypot `website` (con valor → 202 sin guardar), `extra="forbid"`, `EmailStr`. "Lead not found" pasa a español.
- S6. 429 con `Retry-After` y `X-RateLimit-*` **solo si P5 lo confirma**.
- S7. Frontend: campo `website` oculto fuera de pantalla (no `display:none`), `tabIndex={-1}`, `autoComplete="off"`, `aria-hidden`; `LeadCreatePayload.website?: string`.
- S8. Docs: arranque con `--proxy-headers --forwarded-allow-ips=<IP del proxy>` (D1); `security.md` §11 alineado con el limitador en proceso (hoy nombra `slowapi`); decisión de hCaptcha (D4) registrada en `PREGUNTAS.md`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Reloj inyectable y tope de claves con desalojo (S2), sobre la purga de #111 | `api/v1/rate_limit.py`, `tests/unit/test_rate_limit.py` | PR #111 mergeado (P10) | Unit con reloj falso: claves viejas desalojadas al llegar al tope; nunca 429 por tope lleno | done |
| T2 | backend | Función de clave configurable: usuario o IP (S1) | `api/v1/rate_limit.py`, tests | T1 | Unit: dos usuarios en la misma IP tienen baldes distintos; anónimos por IP | done |
| T3 | backend | Baldes separados en auth (S3): limitador por endpoint en `nonce` y `signin`, `/me` y `/refresh` sin limitador estricto | `api/v1/auth/router.py`, `api/v1/auth/google.py` | T2, US-SEC-01 mergeada | Integración: `/auth/me` repetido no consume el balde de signin; el 11.º signin en una hora → 429 | done |
| T4 | backend | `Depends(get_db)` en leads (S4) | `api/v1/leads/dependencies.py` | — | Integración sin override de `get_lead_repository`: `POST /leads` → 202 y la fila existe (regresión de #18) | done |
| T5 | backend | `POST /leads` con límite, honeypot, `extra="forbid"`, `EmailStr`; detail en español (S5) | `api/v1/leads/router.py`, `api/v1/leads/schemas.py` | T4 | 6.º POST en una hora → 429; honeypot con valor → 202 sin fila; campo extra → 422; email inválido → 422 | done |
| T6 | backend | Headers de 429 (S6) | `api/v1/rate_limit.py` | P5 = sí | 429 trae `Retry-After` y `X-RateLimit-Limit`/`-Remaining` | done (P5 = no: sin headers) |
| T7 | frontend | Honeypot en el formulario (S7) | `src/components/contact/LeadForm.tsx`, `src/types/leads.ts` | T5 | Vitest: el campo no es accesible por teclado ni lector de pantalla y se envía vacío | done |
| T8 | docs | Arranque detrás del proxy, §11, ADR 0006 y `PREGUNTAS.md` (S8) | `docs/specs/security.md`, `docs/adr/0006-*.md`, `PREGUNTAS.md`, README de deploy | P1 (solo el comando de arranque), P4 | Docs coinciden con el código | blocked (D1) |

## DoD

- [ ] TDD por tarea.
- [ ] Backend `uv run pytest -q` verde; frontend `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build` verdes.
- [ ] Lighthouse de `/contact` sigue en sus umbrales (accesibilidad 0.9) con el campo honeypot.
- [ ] Límites como constantes con nombre; mensajes de 429 en español.
- [ ] Front y back en el mismo PR. CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- PR #111 (purga) antes de T1. US-SEC-01 antes de T3 (mismo `auth/router.py`).
- D1: solo el comando de arranque con `--forwarded-allow-ips` (T8). El resto no espera.
- El rechazo de `FORWARDED_ALLOW_IPS=*` está en US-SEC-02, no acá.
- hCaptcha, si D4 lo pide ya, es una US propia (cuenta externa + widget).

## Preguntas abiertas

- P4 (D4): ¿honeypot y límite ahora y hCaptcha como US propia, o hCaptcha ya?
- P5: ¿el 429 lleva `Retry-After` y `X-RateLimit-*` (como pide `security.md` §11 y el `AGENTS.md` de `main`) o no (como dicen #107 y #108)?
- P10: ¿se mergea #111 antes y esta US construye encima?
- P1 (D1): IP o red del proxy para `--forwarded-allow-ips`.

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master. Se detectó PR #111 (purga del limitador), que el diseño y el doble check no conocían.
- L2 (2026-12-12): backend T1-T6 en la rama `fix/us-sec-04-rate-limit-contacto`, que parte de `fix/us-sec-01-login-sin-credencial` (PR #116, por el `auth/router.py` compartido) con la rama de PR #111 (purga) mergeada encima.
  - Decisiones tomadas con la recomendación del diseño, a confirmar por Gaspar: P4 = honeypot y límite ahora, hCaptcha fuera de este backlog; P5 = 429 sin `Retry-After` ni `X-RateLimit-*` (como documentan #107 y #108), así T6 se cierra sin headers; P10 = se construye encima de #111.
  - T1: `SlidingWindowRateLimiter` con `clock` inyectable y `max_keys` (por defecto `DEFAULT_MAX_KEYS = 10_000`); las claves se guardan en orden de último acceso y, con la tabla llena, sale la menos usada. Nunca rechaza por tope lleno. La purga de #111 queda igual.
  - T2: `key_func` configurable. `user_or_ip_key` (por defecto): `user:<sub>` si el access token (cookie o Bearer) tiene firma válida, si no `ip:<host>`; sin lectura de base. `client_ip_key` para límites por IP.
  - T3: sin limitador en todo `/auth`; `GET /auth/google/nonce` 60/h por IP y `POST /auth/google/signin` 10/h por IP, cada uno con su balde (`google_nonce_limiter`, `google_signin_limiter`). `/me`, `/refresh` y `/logout` sin limitador estricto.
  - T4: `get_lead_repository(db = Depends(get_db))`, async. Test de integración sin override del repositorio.
  - T5: `POST /leads` 5/h por IP (`public_lead_limiter`), `extra="forbid"`, `EmailStr`, honeypot `website` (con valor → 202 con id nuevo y sin guardar), 404 "Consulta no encontrada". Mensaje de 429: "Demasiadas solicitudes. Intentá de nuevo más tarde." (antes decía "en un minuto", falso para límites por hora).
  - `docs/specs/api_endpoints.md`: fila de `POST /leads`. La tabla general de §0 y `security.md` §11 quedan para T8.
  - Visto al pasar, fuera de alcance: `GET /leads` arma `LeadResponse` sin `created_at` (campo obligatorio); con datos el listado admin daría 500. No se tocó.
  - T7: hecho por frontend en la misma rama (d6f70b0), mergeado acá.
  - Pendiente: T8 (D1).
- L3 (2026-12-19): `main` sumó login con email y contraseña, registro y recuperación (#169, #170), y volvió a poner el límite de 30/120 s sobre todo `/auth`. Gaspar decidió (19/12):
  - #116 con la opción 1: sin login sin contraseña, tampoco en dev. Mergeado en esta rama junto con `main`.
  - Límites por IP y por endpoint también en las rutas de contraseña: `POST /auth/login` 30/h, `POST /auth/register` 10/h, `POST /auth/password-recovery` 5/h (cada pedido puede mandar un email) y `POST /auth/reset-password` 10/h. `POST /auth/google/link` 10/h por usuario, porque necesita sesión.
  - Sin límite global de `/auth`: `/me`, `/refresh` y `/logout` no tienen límite.
  - No se suma otro bloqueo por intentos fallidos (lo trae #172). Se mantiene el de #170 (5 fallos en 5 min por email+IP, con `Retry-After`); ahora usa la tabla con tope de claves y el reloj inyectable.
  - Tests de `test_arca_proxy_api.py` (#176) pasados a `login_as`, porque ya no existe `/auth/login` sin contraseña.
- L4 (2026-12-19): entró #172 a `main` (bloqueo de cuenta por intentos fallidos, RF-P1-20) antes que este PR. Con `main` mergeado:
  - Sale el límite viejo de 5 fallos en 5 min por email+IP: queda un solo bloqueo, el de #172.
  - Siguen los límites por IP en login, registro y recuperación, y no hay límite global de `/auth`.
  - El 429 por IP lleva `Retry-After`, como lo dejó #172 (RF-P1-21, el frontend lo usa para la cuenta regresiva). Queda pendiente la decisión de Gaspar sobre eso; este PR no lo cambia.
  - `test_auth_router_429_emits_retry_after` contaba con que `/me` tuviera límite; ahora prueba el `Retry-After` con el límite de recuperación.
