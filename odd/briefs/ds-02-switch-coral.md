# Brief DS-02 — Switch coral: verificación en toda la app y estándar en DESIGN.md (frontend)

Tarea Kanvas: **DS-02** (grupo DS, estado `proposed`; la aprueba solo Gaspar en el board).
Origen: pedido de Gaspar vía auditor-design (task Kanban `t_08f56d24`). "pdr" = PR: un único PR, en draft desde el primer commit. Rama + PR, **NO mergear**: el merge lo decide Gaspar.

## Baseline

- `origin/main` @ `27041698d38b67ad0de3565fda402a4830e90842` (2026-12-24). El cambio de tema ya está mergeado: PR #188 (`aca5fc18`, ancestro de main).
- Trabajar en un worktree nuevo desde `origin/main` (nunca en el checkout principal: tiene cambios sin commitear ajenos). Activar hooks: `git config core.hooksPath .githooks`. Verificar partida limpia: `python3 odd/elyx/tools/design_sync.py check`.

## Estado actual (verificado contra origin/main, no contra memoria)

El switch ya está resuelto a nivel de tema; **NO reimplementar y NO agregar `colorPalette` ni colores por componente**.

- `frontend/src/components/ui/theme.ts` (slotRecipes.switch, líneas 8–20): `base.root.colorPalette = "brand"`; variante `solid`: `control.bg = "colorPalette.emphasized"`, `thumb._checked.bg = "white"`.
- Tokens semánticos (`theme.ts`): `brand.solid` = coral `brand.400` `#ff7078` en ambos modos; `brand.emphasized` = `brand.200` `#ffccce` (claro) / `brand.800` `#9c1d2a` (oscuro); `brand.focusRing` = `brand.500` (claro) / `brand.400` (oscuro).
- 8 `<Switch.Root>`, todos con `HiddenInput` + `Thumb`, ninguno pisa colores: `frontend/src/components/admin/CouponsAdmin.tsx:217`, `frontend/src/modules/products/components/ProductDetailPage.tsx:190`, `frontend/src/modules/products/components/ProductFormPage.tsx:369`, `frontend/src/modules/products/components/VariantsEditor.tsx:303`, `frontend/src/modules/settings/components/OrderWindowSection.tsx:104`, `frontend/src/modules/settings/components/SettingsPage.tsx:170, 207, 246`.
- `odd/elyx/design/components/forms.elyx` (línea 125) ya documenta activado/desactivado. `DESIGN.md` **no** tiene sección de switch (Components: Buttons, Badges, Tables, Navigation, Logo, Feedback).

## Alcance

### T1 — Verificación en la app (light + dark)

Por cada uno de los 8 switches: estados activado, desactivado, `disabled` y foco por teclado (Tab + visible). El modo oscuro **no fue revisado** en #188: es lo prioritario. Verificar estilos calculados reales (track y thumb en ambos estados, no solo la receta), que el thumb sea blanco también en desactivado, y que no haya regresión de foco. Criterio: evidencia por pantalla (captura light + dark y/o digest DOM de la receta `frontend-local-captures` de la skill toscana-pastry, con el auth/roles mockeados según la página); si un switch no se puede alcanzar sin backend real, declararlo y verificarlo en aislamiento con un harness de tema (render del `Switch` con el sistema de `theme.ts`), sin inventar pantallas. No usar vision_analyze (no funciona en este host): la evidencia es el digest de DOM/estilos calculados y los PNG.

### T2 — Estándar en DESIGN.md

Agregar `### Switches` bajo `## Components` (después de Badges): track activado = coral `brand.solid`, desactivado = `brand.emphasized`, thumb blanco en ambos estados, sin `colorPalette`/colores por componente, foco con `brand.focusRing`. Copy en español, mismo tono que las secciones vecinas. No tocar el resto de DESIGN.md.

### T3 — Correcciones solo si hay defecto

Si T1 encuentra un defecto visual o de foco, se corrige **en `theme.ts`** (nunca por componente), con test (unit de receta/estilos según el patrón de tests de `frontend/src/components/ui/`; si no hay patrón, test que aserte la receta del switch). Si no hay defecto, T3 queda vacío y se dice así en el PR.

### T4 — Sincronización Elyx (obligatoria)

Tocar `theme.ts` o `DESIGN.md` obliga a sincronizar el diseño: `odd/elyx/tools/design_sync.py check` → editar el `.elyx` afectado solo si el cambio visual lo amerita (`components/forms.elyx` es el candidato; los demás `.elyx` con esas fuentes se revisan y se re-stampea afirmando "revisado contra este commit" si no cambia) → `design_sync.py stamp <diseño>` (nunca editar el hash a mano) → `elyx normalize -w <archivo>` + `elyx diagnostics odd/elyx/design` 0/0. Commit aparte: `design(elyx): sync <diseño> to <hash12>`. `check` verde antes de pushear.

## Accesibilidad (decisión pendiente de Gaspar — NO cambiar colores)

Círculo blanco sobre coral `#ff7078` = 2,7:1 (bajo el 3:1 de WCAG para componentes de UI); sobre `brand.emphasized` claro es menor todavía. Los colores los eligió Gaspar: **no cambiarlos en este PR**. En el PR y en un comentario de la task Kanban: reportar el contraste medido en ambos modos y dejar las opciones (aceptar la desviación documentada / thumb con borde oscuro / track más oscuro) para que Gaspar decida. Solo si Gaspar decide un cambio de color se abre trabajo aparte.

## Fuera de alcance

- Ningún cambio de comportamiento, API, backend ni de los 8 sitios de uso (salvo que T1 revele un defecto que no se pueda corregir en el tema — en ese caso, detener y reportar, no parchear por componente).
- No agregar `colorPalette="brand"` por componente: ya es default del tema.
- No mergear, no aprobar la task en Kanvas (proposed → todo es solo Gaspar).

## Gates

- Frontend (secuencialmente, no en paralelo): `npx vitest run src/components/ui` (o los archivos tocados), `npx tsc --noEmit` (filtrar `^\.next/`), `npx eslint` sobre lo tocado, `npm run build`. Worktree sin `node_modules`: `cp -al /root/projects/toscana-pastry/frontend/node_modules node_modules` dentro de `frontend/` del worktree (un symlink rompe el build de Turbopack).
- Backend no se toca: no correr su suite.
- `python3 -m unittest discover -s odd/elyx/tools` si se toca `design_sync.py` (no previsto).
- Cuerpo del PR: qué se verificó (por pantalla, light/dark), qué se documentó, defectos corregidos o "sin defectos", contraste medido y decisión pendiente, y qué quedó afuera. Commits en inglés, scope `ui` o `docs` (`feat(ui): …` no aplica: es verificación/docs; usar `docs(design): …` / `fix(ui): …` según lo que haya).

## Entrega

PR en draft contra `main` desde el primer commit. Al terminar: Kanban — `finish` de la task de frontend-developer con summary de verificación y enlace al PR (done = mergeado a main con suite verde, que lo cierra Gaspar); Kanvas — `note` en DS-02 con el avance (no mover el estado; el CLI de Kanvas no está en este checkout: si falta, editar `kanvas.json` a mano preservando el formato, sin backup manual, verificar `git diff` solo con el cambio intencional y commitear).
