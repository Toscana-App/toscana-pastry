# US-FOOT-01 — Copyright 2027 en el footer del portal

Objetivo: que el footer del portal muestre el copyright con el año fijo 2027, como pidió Gaspar el 2027-01-01 ("tu objetivo será incorporar en el footer del frontend el copyright 2027. Ningún otro cambio"; año confirmado: "2027"). Solo cambia el año de la línea de copyright. Sin cambios de backend, API, copy, estilos ni layout.
Branch: sugerida `fix/us-foot-01-copyright-footer`. Delivery: ask-on-risk. Runners (desde `frontend/`): `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: frontend. Esfuerzo: XS.

## Historia

COMO cliente o negocio que usa la tienda de Toscana
QUIERO ver en el pie de página el copyright de 2027
PARA saber que el sitio pertenece a Toscana y está al día.

## Fuente de verdad

- Pedido de Gaspar (2027-01-01, canal scrum-master): copyright 2027 en el footer, ningún otro cambio, año 2027.
- Código verificado en `main` (378b84f, 2027-01-01), bajo `frontend/`:
  - `src/components/portal/PortalFooter.tsx`: único footer del portal, montado en `src/routes/index.tsx` (l. 22) y `src/routes/_portal.tsx` (l. 47). Ya tiene una línea de copyright (l. 85-89): `© {year} Toscana Pastry. Todos los derechos reservados.`, con el año calculado en el navegador: `useSyncExternalStore(subscribeNoop, getClientYear, getServerYear)` (l. 18-23), `getClientYear = new Date().getFullYear()` y `getServerYear = 2026`. La app monta con `createRoot` (`src/main.tsx` l. 2 y 10), sin hidratación, así que hoy se ve el año del reloj del usuario; `getServerYear` no se usa.
  - `src/components/portal/PortalFooter.test.tsx`: 1 test (no dice "sin gluten" / "sin TACC"; sí dice "harina de almendras").
  - `src/modules/onboarding/components/OnboardingFooter.tsx` es la barra "Configurar más tarde" del onboarding, no el pie de página: fuera de alcance.
- `PortalFooter.tsx` no figura en `odd/elyx/design/sync.json`: no hay diseño Elyx que actualizar.
- Ningún PR abierto toca `PortalFooter.tsx` ni su test (revisado el 2027-01-01).

## Specs

- S1. La línea de copyright queda `© 2027 Toscana Pastry. Todos los derechos reservados.`, con el año fijo en el código. El resto del texto, el nombre de marca, el `Text fontSize="xs" color="fg.muted"` y su contenedor (l. 85-89) no cambian.
- S2. Al fijar el año se quitan `subscribeNoop`, `getClientYear`, `getServerYear`, el `useSyncExternalStore` y su import, que solo servían para calcularlo. Nada más del archivo cambia.
- S3. Fuera de alcance: otros textos del footer, enlaces, contacto, logo, estilos, `OnboardingFooter`, layouts del admin y cualquier otro archivo.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend (test) | Test que fija el copyright 2027 (TDD, primero en rojo) | `src/components/portal/PortalFooter.test.tsx` | PF1 | Test nuevo: con el reloj falso en otro año (`vi.useFakeTimers()` + `vi.setSystemTime(new Date("2030-06-01"))`, y `vi.useRealTimers()` al final), `<PortalFooter />` muestra exactamente "© 2027 Toscana Pastry. Todos los derechos reservados." y no "2030". Falla en `main` (hoy muestra 2030) y pasa con T2. El test existente queda igual | pending |
| T2 | frontend | Año fijo 2027 en la línea de copyright (S1, S2) | `src/components/portal/PortalFooter.tsx` | T1 | El footer renderiza S1; el archivo ya no importa `useSyncExternalStore` ni define `getClientYear`/`getServerYear`/`subscribeNoop`; `git diff` solo toca esas líneas y la l. 87 | pending |
| T3 | frontend (gate) | Puerta final del PR | — | T1, T2 | `npx eslint src`, `npx tsc --noEmit`, `npm test` y `npm run build` verdes; el diff del PR toca solo `PortalFooter.tsx`, `PortalFooter.test.tsx` y el Log de este ODD | pending |

## DoD

- [ ] T1 escrito antes que T2 y visto en rojo en `main`.
- [ ] `npx eslint src`, `npx tsc --noEmit`, `npm test` y `npm run build` verdes en CI.
- [ ] El test existente de `PortalFooter.test.tsx` sin cambios.
- [ ] Ningún cambio de copy, estilo ni layout fuera de la línea de copyright.
- [ ] Un PR con CI verde, enviado a code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Sin bloqueos técnicos. T1 y T2 esperan solo la respuesta a PF1.

## Preguntas abiertas

- PF1 (a confirmar por Gaspar): el footer ya muestra `© {año actual} Toscana Pastry...` calculado en el navegador, así que hoy ya dice 2027. Fijar 2027 en el código hace que en 2028 siga diciendo 2027. Opción A (lo pedido, aplicado en las tareas): año fijo 2027. Opción B: dejarlo automático y cerrar esta US sin cambios de código.

## Log

- L1 (2027-01-01): backlog creado por el Scrum Master desde el pedido de Gaspar y `main` @ 378b84f. 3 tareas en un PR de frontend. PF1 abierta.
