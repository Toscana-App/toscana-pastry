# US-SEC-04 — Rate limiting correcto y formulario de contacto

Estado: **parcialmente bloqueada** (D1 para el arranque detrás del proxy, D4 hCaptcha, P5 headers de 429, PR #111 abierto).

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
| T1 | backend | Reloj inyectable y tope de claves con desalojo (S2), sobre la purga de #111 | `api/v1/rate_limit.py`, `tests/unit/test_rate_limit.py` | PR #111 mergeado (P10) | Unit con reloj falso: claves viejas desalojadas al llegar al tope; nunca 429 por tope lleno | pending |
| T2 | backend | Función de clave configurable: usuario o IP (S1) | `api/v1/rate_limit.py`, tests | T1 | Unit: dos usuarios en la misma IP tienen baldes distintos; anónimos por IP | pending |
| T3 | backend | Baldes separados en auth (S3): limitador por endpoint en `nonce` y `signin`, `/me` y `/refresh` sin limitador estricto | `api/v1/auth/router.py`, `api/v1/auth/google.py` | T2, US-SEC-01 mergeada | Integración: `/auth/me` repetido no consume el balde de signin; el 11.º signin en una hora → 429 | pending |
| T4 | backend | `Depends(get_db)` en leads (S4) | `api/v1/leads/dependencies.py` | — | Integración sin override de `get_lead_repository`: `POST /leads` → 202 y la fila existe (regresión de #18) | pending |
| T5 | backend | `POST /leads` con límite, honeypot, `extra="forbid"`, `EmailStr`; detail en español (S5) | `api/v1/leads/router.py`, `api/v1/leads/schemas.py` | T4 | 6.º POST en una hora → 429; honeypot con valor → 202 sin fila; campo extra → 422; email inválido → 422 | pending |
| T6 | backend | Headers de 429 (S6) | `api/v1/rate_limit.py` | P5 = sí | 429 trae `Retry-After` y `X-RateLimit-Limit`/`-Remaining` | blocked (P5) |
| T7 | frontend | Honeypot en el formulario (S7) | `src/components/contact/LeadForm.tsx`, `src/types/leads.ts` | T5 | Vitest: el campo no es accesible por teclado ni lector de pantalla y se envía vacío | pending |
| T8 | docs | Arranque detrás del proxy, §11, ADR 0006 y `PREGUNTAS.md` (S8) | `docs/specs/security.md`, `docs/adr/0006-*.md`, `PREGUNTAS.md`, README de deploy | P1 (solo el comando de arranque), P4 | Docs coinciden con el código | pending |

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
