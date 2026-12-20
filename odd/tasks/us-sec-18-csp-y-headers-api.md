# US-SEC-18 — CSP en la web y headers en la API

Objetivo: que la web mande una Content-Security-Policy que solo permita los orígenes que usa Toscana, que la API mande sus headers de seguridad y que CI verifique ambos.
Branch: sugerida `fix/us-sec-18-csp-headers-api`, **sobre `main` con #113, #114 y US-SEC-15 mergeados** (`next.config.ts`, URLs de pago, `proxy.ts`). Delivery: ask-on-risk. Runners: `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`, Lighthouse, `uv run pytest -q`.
Capas: frontend + backend + CI + docs. Un solo PR. Esfuerzo: M. Riesgo: medio.
Medida de Gaspar: 14 "Headers de seguridad" (lo que no cubre #113).

## Historia

COMO dueño de Pastelería Toscana
QUIERO que el navegador solo cargue scripts de mi web y de los servicios que uso
PARA que un script inyectado no pueda robar la sesión ni los datos de un cliente.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 14.
- `docs/specs/security.md` §18 (CSP con nonces para inline, `https://accounts.google.com` en `script-src`, `connect-src` y `frame-src`; `frame-ancestors 'none'`; verificación con `curl -sI` sobre `/` y `/api/v1/health`).
- Decisión P17 (2026-12-12): headers básicos en US-SEC-11 y CSP en una US propia.
- PR #113: los 5 headers básicos en `frontend/next.config.ts` con `frontend/src/next-config.test.ts` (que hoy exige que no haya CSP). Su descripción aclara que `infra/Caddyfile` y el `curl -sI` de CI no existen.
- Código verificado en `main` (`c6f2c36`): servicios de terceros en el front: Google Sign-In (`LoginForm`), GA4 (`src/lib/analytics.ts`, `src/lib/ga4-ecommerce.ts`), service worker (`ServiceWorkerRegistrar`), redirect a Mercado Pago (`PaymentCard`, #114). Las fuentes salen de `next/font` (servidas por la propia web). La API (`main.py`) no agrega headers de seguridad.

## Specs

- S1. CSP en la web con nonce por request (generado en `proxy.ts`), `default-src 'self'`, `script-src 'self' 'nonce-…'` + Google Sign-In + GA4, `connect-src 'self'` + origen de la API + Google + GA4, `frame-src` Google, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`. La lista final de orígenes la fija la arquitectura desde el código.
- S2. Modo de entrada según P28 (report-only primero o bloqueo directo).
- S3. La API agrega en todas sus respuestas `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Referrer-Policy: strict-origin-when-cross-origin`, como constantes. HSTS de la API queda en el edge (D1).
- S4. Chequeo de CI con `curl -sI` sobre `/` y `/contact` (`next start`) y `/health` (uvicorn), que falla si falta un header (§18).
- S5. Login con Google, GA4, service worker y paso a Mercado Pago siguen funcionando con la CSP.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend | CSP con nonce (S1, S2) | `frontend/src/proxy.ts`, `frontend/src/proxy.test.ts`, `frontend/next.config.ts`, `frontend/src/next-config.test.ts` | #113, US-SEC-15, P28 | Test rojo primero: el header trae cada directiva; el nonce cambia entre requests; los scripts inline de Next llevan el nonce | pending |
| T2 | frontend | Verificar flujos con la CSP (S5) | e2e de `frontend/e2e/`, Lighthouse | T1 | Login con Google, GA4 y checkout sin violaciones de CSP en consola; Lighthouse en umbrales | pending |
| T3 | backend | Headers en la API (S3) | `backend/src/main.py` (middleware), `backend/tests/integration/api/test_security_headers.py` (nuevo) | US-SEC-13 (mismo archivo) | Test: `/health` y una ruta de `/api/v1` traen los 3 headers | pending |
| T4 | CI | Chequeo de headers (S4) | `.github/workflows/ci.yml` | T1, T3 | Probado en rojo sacando un header; verde con todos | pending |
| T5 | docs | `security.md` §18 | `docs/specs/security.md` | T1-T4 | Texto alineado con el código; Caddy sigue como pendiente de D1 | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `npm test`, `npm run build`, Lighthouse y `uv run pytest -q` verdes.
- [ ] Ninguna violación de CSP en los flujos de login, tienda, checkout y admin.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #113 (headers básicos), #114 (host de Mercado Pago, P11) y US-SEC-15 (`proxy.ts`).
- Si US-SEC-19 suma captcha, su origen entra en la CSP (coordinar el orden).

## Preguntas abiertas

- P28: ¿report-only primero o bloqueo directo?
- P11 (pendiente del backlog anterior): host real de Mercado Pago en producción.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 14 de Gaspar y la decisión P17.
