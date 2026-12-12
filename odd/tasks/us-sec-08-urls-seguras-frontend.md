# US-SEC-08 — Navegación y URLs seguras (frontend)

Objetivo: que el redirect post-login no pueda mandar al usuario a otro sitio, que el link de pago solo apunte a Mercado Pago y que los ids interpolados en rutas de la API vayan codificados.
Branch: sugerida `fix/us-sec-08-urls-seguras`. Delivery: ask-on-risk. Runners: `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: frontend. Sin backend. Esfuerzo: S-M.

## Historia

COMO cliente de Toscana que inicia sesión o paga un pedido
QUIERO que la web solo me lleve a páginas de Toscana o de Mercado Pago
PARA no terminar en un sitio falso por un link manipulado.

## Fuente de verdad

- Diseño: G8 y US-SEC-08 (#10, #9, #28), sección Frontend.
- Doble check: solo revisó backend; esta US no tiene veredicto.
- Código verificado en `main`:
  - `frontend/src/lib/portalRoutes.ts:24-32` `safeRedirectTarget`: acepta todo lo que empieza con `/` y no con `//` (deja pasar `/\evil.com` y `/<TAB>/evil.com`). Tests en `src/lib/portalRoutes.test.ts`.
  - `frontend/src/components/checkout/PaymentCard.tsx:29` `ALLOWED_CHECKOUT_HOSTS = ["mercadopago.com"]`; `:31-43` `toTrustedCheckoutUrl` reconstruye con `new URL(pathname + search, host)` (escapable con `//`) y `mercadopago.com.ar` no pasa `endsWith(".mercadopago.com")`.
  - `frontend/src/services/storeService.ts:27`: `/products/${id}` sin `encodeURIComponent`; el mismo patrón en otros services.
  - `frontend/src/lib/api.ts` (cliente HTTP, tests en `src/lib/api.test.ts`).

## Specs

- S1. `safeRedirectTarget` resuelve con `new URL(raw, BASE)` sobre una base fija (sirve en SSR), exige que el origen sea esa base y devuelve `pathname + search + hash`; si no, `fallback`.
- S2. `toTrustedCheckoutUrl` devuelve `parsed.href` tras validar; rechaza URLs con usuario o password; allowlist explícita de hosts que incluya el host real del `checkout_url` de producción (P11).
- S3. Helper `apiPath` (tagged template) en `src/lib/api.ts` que aplica `encodeURIComponent` a cada valor interpolado.
- S4. Todos los services que interpolan un id en la ruta usan `apiPath`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend | `safeRedirectTarget` por origen (S1) | `src/lib/portalRoutes.ts`, `src/lib/portalRoutes.test.ts` | — | Vitest en tabla: `/a` pasa; `//x`, `/\x`, tab, salto de línea, `https://x`, `javascript:` → fallback | pending |
| T2 | frontend | `toTrustedCheckoutUrl` endurecida (S2) | `src/components/checkout/PaymentCard.tsx` (+ test) | P11 | Vitest: `//evil`, credenciales, host no listado → `null`; host real de prod → URL intacta | pending |
| T3 | frontend | Helper `apiPath` (S3) | `src/lib/api.ts`, `src/lib/api.test.ts` | — | Vitest: `../`, `/`, `?`, `#` en un id salen codificados | pending |
| T4 | frontend | Usar `apiPath` en `src/services/*` (S4) | `src/services/*.ts` | T3 | Ningún service de esa carpeta interpola un id sin `apiPath`; tests verdes | pending |
| T5 | frontend | Usar `apiPath` en `src/modules/*/service.ts` (S4) | `src/modules/*/service.ts` | T3 | Igual que T4 para modules | pending |

## DoD

- [ ] TDD: tablas de casos en Vitest rojas antes del cambio.
- [ ] `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build` verdes; sin `any`.
- [ ] Un PR, CI verde (incluye Lighthouse). El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Independiente: puede ir en paralelo desde el inicio.

## Preguntas abiertas

- P11: ¿cuál es el host real del `checkout_url` que devuelve Mercado Pago en producción (`www.mercadopago.com.ar`)? El diseño sospecha que hoy el link de pago de Argentina puede estar saliendo vacío; conviene verificarlo en prod.

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño (sección Frontend).
