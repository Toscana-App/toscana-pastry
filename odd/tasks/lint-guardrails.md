# Lint frontend endurecido: outtrue + reglas propias (sin recargas ni `title` de ayuda)

Objetivo: endurecer el lint de `frontend/` (Vite + TanStack Router + Chakra UI v3) con el plugin `outtrue` y reglas propias, y corregir todos los hallazgos en el mismo PR. Sin tocar diseño: `DESIGN.md` manda.
Baseline: `origin/main` @ `c77da524` (2026-12-29, merge PR #241). Branch: `chore/lint-guardrails` en worktree `.worktrees/lint-guardrails` desde `origin/main`. Delivery: 1 PR, draft desde el primer commit. Asignee: frontend-developer.

## Estado actual (evidencia en origin/main)

- `frontend/eslint.config.mjs`: flat config de `typescript-eslint` + `react-hooks` (`set-state-in-effect` en error). Sin `outtrue`, sin `no-restricted-syntax`. `frontend/package.json`: sin `outtrue` en `devDependencies` (baseline 0 hallazgos).
- Navegación interna ya usa `Link as NextLink` desde `@/router/navigation` (compat layer sobre TanStack Router; ver `frontend/src/components/layout/Navbar.tsx:5`). Los `<a href="/...">` planos quedan como recarga completa: 8 en los formularios de auth — `LoginForm.tsx:498,502`, `PasswordRecoveryForm.tsx:69,127`, `PasswordResetForm.tsx:118,195`, `RegistrationForm.tsx` (2) — y no hay `window.location` en `frontend/src` (verificado con `rg` en el worktree). La regla propia debe cubrir ambos patrones de todos modos.
- Medición previa aportada por Gaspar (baseline 0 hallazgos), a reconfirmar por el implementador antes de editar: 14 `outtrue/link-for-navigation`, 1 `outtrue/no-redundant-aria-label` (`Navbar.tsx`), 8 recargas completas, 3 `title` de ayuda (`InvoiceDetail.tsx:533`, `OrderDetailPage.tsx:519`, `OrdersPage.tsx:173`), 2 campos sin label (`DocumentDetail.tsx:360` — Input QR sin label/aria-label; `TagsInput.tsx:55` — Input de draft sin label/aria-label).
- Referencia de configuración `outtrue`: su README y `https://www.fluidfunctionalism.com/r/guardrails.json` (lista `outtrueRules` en `checks.mjs`, opciones `layoutOnly` en `plugin.mjs`). Decidir si `layoutOnly` (p. ej. `layoutOnly-classname`) aporta; si no, no lo activar.

## Specs

- **S1. Dependencia.** `outtrue` `^1.1` como `devDependency` ÚNICA nueva, en `frontend/package.json` + lockfile. Sin otras deps nuevas, sin shadcn CLI, sin vendorizar `fluid-guardrails/`, sin instalar la skill de Fluid.
- **S2. Configuración.** En `frontend/eslint.config.mjs`: registrar el plugin `outtrue` con sus reglas genéricas (las de `guardrails.json`, salvo lo que decida D1) y sumar reglas propias con `no-restricted-syntax` contra (a) `<a href="/...">` interno y `window.location` (recarga completa) y (b) `title` usado como texto de ayuda. Reglas nuevas en `error`, no `warn`, salvo justificación explícita en el PR.
- **S3. Correcciones en el mismo PR.** Todos los hallazgos del baseline corregidos: los 14 `link-for-navigation`, el `aria-label` redundante de `Navbar.tsx`, las 8 recargas (migrar a `Link` de `@/router/navigation`), los 3 `title` (reemplazar por ayuda visible / `aria-describedby` / texto asociado, sin cambiar copy de diseño) y los 2 campos sin label (label visible o `aria-label`).
- **S4. Sin regresión de diseño.** Si se tocan fuentes de `odd/elyx/design/sync.json` (p. ej. `Navbar.tsx`, `LoginForm.tsx`, `PasswordRecoveryForm.tsx`, `PasswordResetForm.tsx`, `RegistrationForm.tsx`), actualizar la `.elyx` correspondiente y stampear con `design_sync.py stamp` (nunca a mano). Si un fix no cambia la superficie de diseño, documentarlo en el PR; no stampear diseños ajenos.
- **S5. Gate verde.** `npx eslint src`, `npx tsc --noEmit`, `npm test` (vitest) y `npm run build` en verde, en ese orden, desde `frontend/`.

## Decisiones

- **D1. Alcance de reglas de `outtrue`.** Recomendación: activar las reglas genéricas de `guardrails.json` y evaluar `layoutOnly` solo si una regla de layout aporta sin ruido (el frontend ya usa tokens Chakra; `layoutOnly-classname` es el candidato a revisar). Pendiente de decisión del implementador con evidencia (hallazgos antes/después); no activar reglas de layout sin evidencia de que cazan algo real.
- **D2. Severidad de las reglas propias.** Recomendación: `error` para `<a href="/...">` / `window.location` y para `title` como ayuda. Pendiente de OK implícito en el gate: si una regla produce falsos positivos legítimos (p. ej. enlace externo o `mailto:`), se acota el selector, no se baja la severidad.
- **D3. `title` como ayuda.** Recomendación: ayuda visible con texto asociado (`aria-describedby`) o label; `title` solo queda para tooltips reales si alguna regla lo permite. Pendiente: criterio del implementador por caso, sin cambiar copy visible salvo que sea necesario para la asociación accesible.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: este ODD + brief | `odd/tasks/lint-guardrails.md`, `odd/briefs/lint-guardrails.md` | — | Archivos creados contra baseline `c77da524`; commiteados en `chore/lint-guardrails` junto con el registro Kanvas | Status: DONE [creado 2026-12-29] |
| T1 | Config: `outtrue` + reglas propias | `frontend/package.json`, lockfile, `frontend/eslint.config.mjs` | — | `outtrue@^1.1` devDependency única; plugin registrado con reglas genéricas; `no-restricted-syntax` contra `<a href="/...">`/`window.location` y `title` de ayuda; `npx eslint src` reporta el baseline esperado (no 0) | Status: OPEN |
| T2 | Correcciones de hallazgos | 14 `link-for-navigation` + `Navbar.tsx` (aria-label) + 4 formularios auth + `InvoiceDetail.tsx`, `OrderDetailPage.tsx`, `OrdersPage.tsx` + `DocumentDetail.tsx`, `TagsInput.tsx` | T1 | `npx eslint src` en 0 errores; navegación interna vía `Link`; sin `title` de ayuda ni campos sin label | Status: OPEN |
| T3 | Elyx + gate final | `.elyx` de las fuentes de sync.json tocadas (si aplica) | T2 | `design_sync.py stamp` ejecutado si hubo fuentes tocadas; `eslint` + `tsc --noEmit` + `npm test` + `npm run build` verdes | Status: OPEN |

## Status

- Baseline de verificación: `origin/main` @ `c77da524` (2026-12-29).
- Orden de delivery: T0 → T1 → T2 → T3, un solo PR `chore/lint-guardrails`, draft desde el primer commit. Este commit de scrum-master (T0 + Kanvas) NO se pushea: el frontend-developer usa la misma rama y abre el único PR.
- Pendiente explícito: aprobación humana de la propuesta Kanvas (`proposed` → `todo` la aprueba solo Gaspar en el board).

## Log

- L1 (2026-12-29): pedido de Gaspar (tarea aprobada). Worktree `.worktrees/lint-guardrails` desde `origin/main` @ `c77da524`; el checkout principal quedó intacto (detrás ~461 commits, con cambios sin commitear ajenos). Verificado en el worktree: config sin `outtrue`, los 8 `<a href="/...">` en auth y la ausencia de `window.location`; `Navbar.tsx`, `LoginForm.tsx` y los formularios de auth son fuentes de `sync.json`.
- L2 (2026-12-29): ODD + brief creados; tarea registrada en Kanvas (grupo GS, `proposed`, `--as scrum-master`). Pendiente: aprobación humana y ejecución por frontend-developer.
- L3 (2026-12-29): T1+T2 implementados por frontend-developer en `chore/lint-guardrails`. `outtrue@^1.1.1` devDependency única; 48 reglas genéricas de `guardrails.json` en `error` (excluidas `layout-only-classname` y `no-reach-in-selectors`: necesitan carpeta de primitivas `src/components/ui` inexistente en este frontend Chakra; sin evidencia de hallazgos). Reglas propias `no-restricted-syntax` en `error`: `<a href="/...">` literal, `window.location`, `title` en `Button`. Baseline reconfirmado: 24 hallazgos (14 `link-for-navigation`, 1 `no-redundant-aria-label`, 3 `title`, 6 `<a href>` literales; `RegistrationForm` tenía 1 `<a>` con href expresado por searchParams, no 2 literales). Correcciones: 14 `Button onClick router.push` → `Button asChild` + `NextLink`; 7 `<a>` de auth → `NextLink`; los 3 `title` → texto visible con la misma copy; `aria-label` en los 2 inputs sin label. Tests: stubs `Link` en 9 mocks de `navigation` (+ 2 formularios que usaban el módulo real), aserción de `title` → texto visible, 2 CTA `button` → `link` (asChild renderiza enlace real).
- L4 (2026-12-29): Gate final en verde desde `frontend/`: `npx eslint src` exit 0, `npx tsc --noEmit` exit 0, `npm test` 119 files / 1138 tests passed, `npm run build` exit 0. Elyx: fuentes tocadas en 14 diseños; sin cambios de superficie visual (mismo render vía `asChild`, copy idéntica ahora visible) — se stampea con `design_sync.py stamp` tras el commit de código. Kanvas: GS-13 queda `proposed` (la aprobación es de Gaspar; no se falsificó el estado).
