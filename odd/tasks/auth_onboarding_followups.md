# ODD — Ajustes de onboarding: "Local comercial", contraste de opciones e hidratación del Navbar

Base: `feature/auth-onboarding-polish` (4f7e13af, PR #194 sin mergear). PR nuevo contra `main`.
Rama: `feature/onboarding-followups` · Kanvas: DS-04

## Specs

**S1 — Eyebrow "Local comercial".** El eyebrow "Onboarding · Tu negocio" se elimina y pasa a ser "Local comercial"
en todos los lugares donde aparece. StepHeader ya lo pasa a mayúsculas: en el código se escribe "Local comercial".
- `frontend/src/app/onboarding/business/page.tsx:130`
- `odd/elyx/design/screens/onboarding-business.elyx` (el `doc:` y el `contents:`, este último "LOCAL COMERCIAL")

**S2 — Opciones de "Tu cuenta" sin seleccionar.** Hoy el título usa `fg.muted` y parecen deshabilitadas.
- `frontend/src/app/onboarding/choice/page.tsx`, `RadioCard.ItemText`: `color="fg"` siempre. El peso sigue igual
  (semibold seleccionada, medium sin seleccionar). La descripción sigue en `fg.muted`.
- `odd/elyx/design/screens/onboarding-choice.elyx`: `optionPersonalLabel` y `optionBusinessLabel` con `tokens.colors.fg`.

**S3 — Hidratación del Navbar (React #418).** En páginas con sesión, `next dev` reporta "Hydration failed":
el servidor renderiza el link "Login" (`<a href="/login">`) y el cliente el botón "Menú" (AdminMenu) o el carrito.
Visto en /onboarding/choice, /onboarding/business, /onboarding/business/status y /admin con la sesión mockeada,
en la rama base. Archivos: `components/layout/Navbar.tsx`, `contexts/AuthContext.tsx`.
- Primero reproducir y confirmar la causa raíz. Hipótesis sin verificar: el `Suspense` del Navbar hidrata después
  de que `AuthProvider` ya resolvió `/auth/me`.
- El primer render del cliente debe coincidir con el del servidor. No usar `suppressHydrationWarning`.
- No agregar un salto de layout: la barra conserva su alto.

## Tasks (TDD: el test en rojo primero)
- [x] T1 = S1, con test que espera "Local comercial" y la ausencia de "Tu negocio" en `business/page.test.tsx`.
- [x] T2 = S2, con test.
- [x] T3 = S3, con un test que falle por el mismatch antes del fix (`renderToString` + `hydrateRoot`).
- [x] T4 = Elyx: actualizar y correr `python3 odd/elyx/tools/design_sync.py stamp <diseño>` (nunca a mano);
      `design_sync.py check` y `elyx diagnostics odd/elyx/design` limpios.
- [x] T5 = Gates en `frontend/`: `npx tsc --noEmit`, `npx eslint src`, `npx vitest run` (base: 1081 en verde),
      `npm run build`. Actualizar DS-04 en `kanvas.json` (edición textual, sin reformatear el archivo).
- [ ] T6 = Push y `gh pr create --base main`.

## Log
- L1 (2026-12-24): causa raíz S3 confirmada: `AuthProvider` inicia `user=null, loading=true`; `Navbar` ramificaba por `isAuthenticated` ignorando `loading`. El HTML del servidor trae Login y, si la hidratación corre tras resolver `/auth/me`, el primer render cliente trae Menú/carrito (React #418). Fix: placeholder con mismo alto (44px + ColorModeButton) mientras `loading`; botón Login también 44px. Gates: tsc 0, eslint 0 (12 warnings preexistentes), vitest 1085, build 0, design_sync check ok, elyx diagnostics 0 errores.
- L2 (2026-12-24, verificación en navegador, PR #195): S3 seguía en rojo. Causa real: el `Suspense` del Navbar hidrata DESPUÉS de que `AuthProvider` ya puso `loading=false`, así que `loading` no sirve como guard de hidratación (verificado: choice, negocio, status, admin y home-anon con errores>=1; choice-slow con 2 s de delay daba 0). Fix: `useSyncExternalStore(subscribeNoop, () => true, () => false)` en `Navbar`; placeholder mientras `!hydrated || loading`. El segundo error de `status` (atributos cerca de ColorModeProvider) desapareció con este fix: era parte del mismo árbol de hidratación; no se tocó `ColorModeProvider`. Test corregido: `renderToString` con loading=true + `hydrateRoot` con loading=false (sesión y anónimo), verificando `onRecoverableError`/`console.error` — fallaba con el código anterior. Verificación: verify.cjs 6/6 casos con errores=0, nav=69. Gates: tsc 0, eslint 0 (11 warnings), vitest 1086, build 0, design_sync check ok, elyx diagnostics 0.

## Fuera de scope
"Paso 1 · Tu negocio" (onboarding de tenant), "Solicitudes de negocio" (admin) y la opción "Comercio".
No mergear nada.

## En el cuerpo del PR
Declarar que incluye los commits de #194 y que #194 se mergea primero. Reportar la causa raíz de S3 y la salida real de los gates.
