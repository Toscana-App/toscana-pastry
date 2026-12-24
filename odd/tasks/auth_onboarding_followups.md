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
- [ ] T1 = S1, con test que espera "Local comercial" y la ausencia de "Tu negocio" en `business/page.test.tsx`.
- [ ] T2 = S2, con test.
- [ ] T3 = S3, con un test que falle por el mismatch antes del fix (`renderToString` + `hydrateRoot`).
- [ ] T4 = Elyx: actualizar y correr `python3 odd/elyx/tools/design_sync.py stamp <diseño>` (nunca a mano);
      `design_sync.py check` y `elyx diagnostics odd/elyx/design` limpios.
- [ ] T5 = Gates en `frontend/`: `npx tsc --noEmit`, `npx eslint src`, `npx vitest run` (base: 1081 en verde),
      `npm run build`. Actualizar DS-04 en `kanvas.json` (edición textual, sin reformatear el archivo).
- [ ] T6 = Push y `gh pr create --base main`.

## Fuera de scope
"Paso 1 · Tu negocio" (onboarding de tenant), "Solicitudes de negocio" (admin) y la opción "Comercio".
No mergear nada.

## En el cuerpo del PR
Declarar que incluye los commits de #194 y que #194 se mergea primero. Reportar la causa raíz de S3 y la salida real de los gates.
