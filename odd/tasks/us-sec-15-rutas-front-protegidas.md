# US-SEC-15 — Rutas del front protegidas por defecto

Objetivo: que toda pantalla del front pida sesión salvo una lista pública explícita, y que las pantallas de gestión pidan rol admin.
Branch: sugerida `fix/us-sec-15-rutas-front-protegidas`, sobre `main` con #114 mergeado (toca `portalRoutes.ts` y el redirect post-login). Delivery: ask-on-risk. Runners: `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: frontend. Un solo PR. Esfuerzo: S. Riesgo: medio (la API ya protege los datos; esto cierra la UI).
Medidas de Gaspar: 12 "Login en cada ruta" (parte web) y 8 "Que nadie se ponga admin" (parte de pantallas).

## Historia

COMO dueño de Pastelería Toscana
QUIERO que ninguna pantalla interna se abra sin sesión y que las de gestión solo se abran como admin
PARA que un cliente no vea ni la estructura del back office.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medidas 8 y 12.
- `docs/specs/security.md` §6 (web: redirige a `/auth` sin sesión; guard por pantalla) y §21 (roles siempre desde el servidor).
- La parte de API la cubre US-SEC-01 (#116, `test_public_routes_allowlist.py`).
- Código verificado en `main` (`c6f2c36`):
  - `frontend/src/proxy.ts`: protege solo `/my-orders`, `/carrito`, `/checkout`, `/dashboard`, `/profile`, `/admin`, `/products`, `/onboarding`. `/dashboard` no existe como ruta.
  - Quedan afuera del proxy: `/pedidos`, `/presupuestos`, `/productos`, `/tienda/[id]`.
  - `frontend/src/app/pedidos/layout.tsx`, `presupuestos/layout.tsx`, `productos/layout.tsx`: `<ProtectedRoute>` sin `requiredRole`; `admin/layout.tsx` sí usa `requiredRole="admin"`.
  - Públicas hoy: `/`, `/contact`, `/login`, `/entrega/[token]`, `/unauthorized`, `robots.ts`, `sitemap.ts`.

## Specs

- S1. `proxy.ts` pasa a negar por defecto: toda ruta pide la cookie de sesión salvo una allow-list pública con nombre (`PUBLIC_PATHS`) y los assets estáticos.
- S2. Allow-list inicial: `/`, `/contact`, `/login`, `/entrega/[token]`, `/unauthorized`, `/robots.txt`, `/sitemap.xml`, `/manifest.json`, íconos y archivos de `public/`. `/tienda/[id]` según P22.
- S3. `/pedidos`, `/presupuestos` y `/productos` usan `requiredRole="admin"` si P22 lo confirma.
- S4. Sin sesión, el redirect a `/login` lleva `from` validado con `safeRedirectTarget` (#114).
- S5. Se saca `/dashboard` de la lista (no existe).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend | Tests del proxy (S1, S2, S4) | `frontend/src/proxy.test.ts` | — | Rojo primero: cada ruta pública pasa sin cookie; `/pedidos`, `/presupuestos`, `/productos`, una ruta inventada → redirect a `/login?from=` | pending |
| T2 | frontend | Proxy que niega por defecto (S1, S2, S5) | `frontend/src/proxy.ts` | T1, #114 | T1 verde; `matcher` sin lista de rutas privadas | pending |
| T3 | frontend | Rol admin en pantallas de gestión (S3) | `frontend/src/app/pedidos/layout.tsx`, `presupuestos/layout.tsx`, `productos/layout.tsx` + tests | P22 | Con rol `customer` o `negocio` → `/unauthorized`; con admin → la pantalla | blocked (P22) |
| T4 | frontend | Chequeo final | — | T1-T3 | `eslint`, `tsc`, `npm test`, `npm run build` y Lighthouse verdes | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `npm test` y `npm run build` verdes; Lighthouse en umbrales.
- [ ] Ninguna pantalla nueva queda pública sin sumarla a `PUBLIC_PATHS` a propósito.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #114 (`safeRedirectTarget`).
- Antes de US-SEC-18, que también toca `proxy.ts` (CSP con nonce).

## Preguntas abiertas

- P22: ¿`/pedidos`, `/presupuestos` y `/productos` son solo de admin? ¿`/tienda/[id]` es pública o pide sesión?

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde las medidas 8 y 12 de Gaspar.
