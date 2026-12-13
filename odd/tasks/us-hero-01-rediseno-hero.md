# US-HERO-01 — Rediseño del hero del portal

Objetivo: rediseñar el hero de `/` (`frontend/src/components/portal/hero_section.tsx`) siguiendo el diseño de product-designer. Se mantiene la estructura actual (buscador, badge, titular, subtítulo, CTAs, beneficios) y se suma una imagen en arco. Una columna alineada a la izquierda en mobile, dos columnas desde `md`. Sin cambios de backend ni de API.
Branch: sugerida `feat/us-hero-01-rediseno-hero`. Delivery: ask-on-risk. Runners (desde `frontend/`): `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`; Lighthouse en CI (job `frontend-lighthouse`).
Capas: frontend, docs. Esfuerzo: M. Prioridad: T5 (CTA "Mis pedidos") primero, después layout (T3) e imagen (T6), como pide el diseño.

## Historia

COMO cliente o negocio que entra a la tienda desde un link de WhatsApp
QUIERO ver qué vende Toscana y llegar al catálogo o a mis pedidos sin leer una frase entera
PARA pedir o seguir mi pedido rápido desde el teléfono.

## Fuente de verdad

- **Diseño (manda sobre este ODD en lo visual):** Doc "Rediseño del hero toscana-pastry" https://claude.ai/artifact/5dUkeJeS1M52rkxdSpabNN y maqueta https://claude.ai/artifact/BU4ZMdoeKpN7pvM7d5n1Bf (móvil 360, tablet 768, escritorio 1280, claro y oscuro).
- Sistema de diseño: `DESIGN.md` raíz y `frontend/src/components/ui/theme.ts`. `.claude/design/DESIGN.md` es otro análisis y no aplica.
- Reglas de stack (en PR #108 y #124, todavía no en `main`): `.claude/rules/chakra-ui.md` (mobile first, tokens, breakpoints por defecto, `hideBelow`/`display` en vez de `useBreakpointValue`) y `.claude/rules/react.md` (tests junto al archivo, consultas por rol).
- Código verificado en `main` (c6f2c36, 2026-12-11), bajo `frontend/`:
  - `src/components/portal/hero_section.tsx`: `HeroSection`, `HERO_ATTRIBUTES` (3 ítems `{label, status}`), `CATALOG_ANCHOR = "catalogo"`. Hoy: bloque centrado (`textAlign="center"`, `maxW="3xl"`, l. 31-32), titular en rem fijos, CTA coral de 56px y "Mirá tus pedidos" como link dentro de una frase (l. 84), 3 tarjetas centradas sin ícono (l. 101-120). Animación `hero-rise` 600ms con `_motionReduce`.
  - `src/components/portal/hero_section.test.tsx`: 5 tests (h1 único, links, buscador, botón Buscar fuera del input, lista "Etiquetas del catálogo").
  - `src/components/icons/sprite.tsx`: `IconSprite` con símbolos `whatsapp`, `cart`, `user`, `search`; montado en `src/app/layout.tsx`.
  - `src/components/ui/theme.ts`: keyframes `hero-rise` y `hero-slide` (esta última hoy sin uso); tokens semánticos `bg`, `fg`, `brand.*`, `green.fg`.
  - `src/components/layout/BrandLogo.tsx`: patrón de `next/image` con un archivo por modo (`_dark={{ display }}`).
  - `src/app/page.tsx`: monta `HeroSection` y el catálogo en `#catalogo`. `/my-orders` está en `src/app/(portal)/`, cuyo layout manda a `/login?from=` sin sesión.
  - `src/components/cart/CartPageAccessibility.test.tsx` mockea `jest-axe` (devuelve `violations: []` fijo); `vitest.accessibility.setup.ts` tiene `checkAccessibility` con axe real.
  - No hay carpeta `public/images/`. El isotipo oficial está en `docs/images/Toscana Iso 01.svg` (12,8 KB).
  - `.github/workflows/ci.yml`: Lighthouse sobre `/` y `/contact` (performance ≥ 0,8; accesibilidad, buenas prácticas y SEO ≥ 0,9) y crawl de links.
- `DESIGN.md` l. 133 ("There is no product imagery") y l. 285 ("Don't invent mascots or product photos"); `PRODUCT.md` l. 56 ("No real product photos ... exist. Do not fabricate them").

## Specs

- S1. Layout: `Container maxW="6xl"`, `px={{ base: 6, md: 8 }}`, `pt={{ base: 8, md: 12, lg: 16 }}`, `pb={{ base: 12, md: 16 }}`. `Grid` con `templateColumns={{ base: "1fr", md: "minmax(0,7fr) minmax(0,5fr)", lg: "minmax(0,6fr) minmax(0,5fr)" }}`, `gap={{ base: 8, md: 10, lg: 12 }}`, `alignItems="center"`. Texto con `textAlign="start"`. Orden en base: texto, imagen, beneficios. `HeroSearchNav` queda arriba sin cambios.
- S2. Badge "Horneando momentos": `Badge colorPalette="brand" variant="subtle" size="md" rounded="full"` con un punto de 6px `bg="brand.solid"` `aria-hidden`, `mb={4}`.
- S3. Titular `h1#hero-title`: mismo copy y acento (`brand.fg` en la segunda línea), `fontSize={{ base: "4xl", md: "5xl", xl: "6xl" }}`, `lineHeight="1.05"`, `fontWeight="extrabold"`, `maxW="16ch"`, `textWrap: balance`. Subtítulo: mismo copy, `fontSize={{ base: "md", md: "lg" }}`, `mt={{ base: 5, md: 6 }}`, `maxW="52ch"`, `color="fg.muted"`.
- S4. CTAs en `Stack direction={{ base: "column", sm: "row" }} gap={3} mt={7}`: "Ver el catálogo" `colorPalette="brand" size="xl"` a `#catalogo` (mantiene la flecha y su animación); "Mis pedidos" `variant="outline" size="xl" borderColor="fg.muted"` con `NextLink` a `/my-orders`. Los dos `w={{ base: "full", sm: "auto" }}` y 48px de alto. La frase "¿Ya pediste? ... y en qué estado está cada uno." se va. "Mis pedidos" se muestra con y sin sesión, como hoy (PH5).
- S5. Imagen `HERO_MAIN`: constante `HERO_IMAGE = { src, alt }` en `hero_section.tsx`; `next/image` con `fill`, `sizes="(min-width: 48em) 42vw, 100vw"`, `priority`, `objectFit="cover"`. Contenedor `position="relative" overflow="hidden" borderTopRadius="full" borderBottomRadius="2xl" bg="bg.muted"`, `aspectRatio={{ base: 4/3, md: 4/5 }}`, `maxH="560px"` desde `lg`. Sin texto encima y sin animación de entrada (es el LCP). Mientras sea placeholder: `alt=""`.
- S6. Capa de acento detrás de la imagen: `bg="brand.muted"`, desplazada 16px abajo a la derecha, mismo radio, `display={{ base: "none", md: "block" }}`, animación `hero-slide` con `_motionReduce={{ animation: "none" }}`, `aria-hidden`. Sin sombras ni gradientes.
- S7. Placeholder `frontend/public/images/hero/placeholder.svg`: hecho desde `docs/images/Toscana Iso 01.svg` sin redibujar (`PRODUCT.md` l. 48), fondo transparente (el fondo lo da el contenedor `bg.muted`), roseta tenue. En oscuro, `_dark={{ filter: "invert(1)" }}` mientras sea placeholder, como la maqueta (PH6).
- S8. Beneficios: un solo `Box as="ul" role="list" aria-label="Etiquetas del catálogo"`, `bg="bg.panel" borderWidth="1px" borderColor="border" rounded="xl"`, `mt={{ base: 10, lg: 14 }}`. En base, filas de 64px con ícono a la izquierda y `borderTopWidth="1px"` entre ítems; desde `md`, 3 columnas con `divideX="1px"` y texto centrado bajo el ícono. `HERO_ATTRIBUTES` suma `icon` (id del símbolo). Ícono de 20px en un círculo de 40px `bg="brand.subtle" color="brand.fg"`, `aria-hidden`. Etiqueta en `fg` semibold, estado en `green.fg`. Mismos 3 textos (PH3). Se mantiene `hero-rise` con su escalonado.
- S9. Íconos nuevos en `IconSprite`: `wheat-off` (Sin gluten), `leaf` (100 % Natural), `cake-slice` (Ricos), de Lucide (licencia ISC), `viewBox="0 0 24 24"`, `stroke="currentColor"`, mismo formato que `cart` y `user`.
- S10. Reglas generales: ningún hex, shade crudo (`brand.400`) ni `fontFamily` en el componente; tamaños en tokens; los dos modos sin estilos propios por modo (salvo S7); toda animación con `_motionReduce={{ animation: "none" }}`; foco con el `focusRing` de Chakra. Fuera de alcance: navbar global, `HeroSearchNav`, catálogo, footer, `WhatsAppFloat` y renombrar `hero_section.tsx`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend | Símbolos `wheat-off`, `leaf` y `cake-slice` en el sprite (S9) | `src/components/icons/sprite.tsx`, `src/components/icons/sprite.test.tsx` (nuevo) | — | Unit: `IconSprite` renderiza `symbol#wheat-off`, `#leaf` y `#cake-slice` con `viewBox="0 0 24 24"` y trazo `currentColor`; los 4 símbolos de hoy siguen; comentario con la fuente y la licencia ISC | pending |
| T2 | frontend (asset) | Placeholder del slot `HERO_MAIN` (S7) | `public/images/hero/placeholder.svg` (nuevo) | PH6, PH7 | Sale del isotipo oficial sin redibujar, sin metadata de editor ni scripts, fondo transparente; se ve en claro y, con el filtro de S7, en oscuro | pending |
| T3 | frontend | Layout en grilla y alineación a la izquierda (S1, S10) | `src/components/portal/hero_section.tsx`, `hero_section.test.tsx` | — | < 768px: una columna a la izquierda en el orden texto, imagen, beneficios; ≥ 768px: dos columnas 7:5; ≥ 1024px: 6:5. Sin scroll horizontal a 320px. Los 5 tests actuales siguen verdes (salvo el link que cambia en T5) | pending |
| T4 | frontend | Badge, titular y subtítulo con tokens (S2, S3) | `src/components/portal/hero_section.tsx`, `hero_section.test.tsx` | T3 | Un solo `h1` con "Pastelería natural," y "para cada momento."; badge con el texto "Horneando momentos" y punto `aria-hidden`; tamaños con tokens `4xl`/`5xl`/`6xl`, sin rem fijos | pending |
| T5 | frontend | CTA secundario "Mis pedidos" como botón de 48px (S4) | `src/components/portal/hero_section.tsx`, `hero_section.test.tsx` | T3, PH2, PH5 | Test: link `/ver el catálogo/i` a `#catalogo` y link `/mis pedidos/i` a `/my-orders` (reemplaza `/mirá tus pedidos/i`); ya no está la frase "¿Ya pediste?"; los dos botones `size="xl"`; apilados a ancho completo en base y en fila desde `sm`; en 360×740 "Ver el catálogo" se ve completo sin scroll | pending |
| T6 | frontend | Imagen en arco y capa de acento (S5, S6) | `src/components/portal/hero_section.tsx`, `hero_section.test.tsx` | T2, T3, PH1, PH4 | Test: la imagen tiene `alt=""` y usa `HERO_IMAGE.src`; `next/image` con `priority`, `fill` y los `sizes` de S5; arco arriba y 2xl abajo; 4:3 en base y 4:5 desde `md`; capa `brand.muted` solo desde `md`, `aria-hidden`; la imagen no tiene animación de entrada | pending |
| T7 | frontend | Panel de beneficios con ícono (S8) | `src/components/portal/hero_section.tsx`, `hero_section.test.tsx` | T1, T3, PH3 | Test: la lista "Etiquetas del catálogo" tiene `HERO_ATTRIBUTES.length` ítems con etiqueta y estado; cada ícono tiene `aria-hidden="true"`; un solo panel con bordes de 1px, sin sombras; filas en base, 3 columnas desde `md` | pending |
| T8 | frontend (test) | Accesibilidad con axe real | `src/components/portal/hero_section.test.tsx` (o `HeroSectionAccessibility.test.tsx` nuevo) | T3 a T7 | `checkAccessibility` de `vitest.accessibility.setup.ts` sobre `<HeroSection />` sin violaciones, sin mockear `jest-axe` (el test del carrito lo mockea y no verifica nada). Un solo `h1`; la sección mantiene `aria-labelledby="hero-title"` | pending |
| T9 | frontend (QA) | Verificación visual, responsive, teclado y motion | `odd/evidence/us-hero-01-*.png` (capturas) | T3 a T7, PH8 | Capturas en claro y oscuro: 360×740 (CTA primario visible, sin scroll horizontal), 768×1024 (dos columnas, titular sin palabras cortadas), 1280×800 (arco a la derecha, capa peach visible), 320px y zoom 200% sin solapamientos. Tab: buscador → Ver el catálogo → Mis pedidos, con foco visible; badge, imagen e íconos no reciben foco. Con `prefers-reduced-motion: reduce` no hay animaciones. Contraste: borde del secundario en `fg.muted` | pending |
| T10 | frontend (gate) | Puerta final del PR | — | T1 a T9 | `npx eslint src`, `npx tsc --noEmit`, `npm test` y `npm run build` verdes; job Lighthouse de CI en `/` con performance ≥ 0,8 y accesibilidad ≥ 0,9; crawl de links sin errores; ningún hex ni `fontFamily` en `hero_section.tsx` | pending |
| T11 | docs | `DESIGN.md` permite fotos reales de productos Toscana | `DESIGN.md` (l. 133 y l. 285) | PH1 (respuesta de Gaspar) | Con "sí": las dos líneas dicen que se permiten solo fotos reales de productos Toscana (hero y tarjetas del catálogo), nunca de stock; el resto del documento sin cambios. Con "no": T6 queda solo con el placeholder y se replantea con product-designer | blocked |
| T12 | frontend | Foto real en `HERO_MAIN` | `public/images/hero/` (archivo de Gaspar), `src/components/portal/hero_section.tsx` (`HERO_IMAGE`) | T6, T11, foto de Gaspar | Solo cambia `HERO_IMAGE`: `src` a la foto (1200×1500, 4:5, WebP, ≤ 200 KB, motivo centrado para recortar a 4:3) y `alt` que describe el producto; se quita el filtro de oscuro de S7; el test de `alt=""` pasa a esperar el `alt` nuevo; Lighthouse sigue en verde | blocked |

## DoD

- [ ] TDD por tarea: cada cambio de `hero_section.tsx` entra con su test en `hero_section.test.tsx`.
- [ ] `npx eslint src`, `npx tsc --noEmit`, `npm test` y `npm run build` verdes.
- [ ] Ningún test existente modificado para hacerlo pasar, salvo el del link de pedidos, que cambia por diseño (T5).
- [ ] Test de axe real sin violaciones (T8).
- [ ] Capturas de T9 en `odd/evidence/` y enlazadas en el PR.
- [ ] Lighthouse de CI en `/`: performance ≥ 0,8 y accesibilidad ≥ 0,9.
- [ ] Sin hex, shades crudos ni `fontFamily` inline en el componente; modo claro y oscuro revisados.
- [ ] Un PR con CI verde (T1 a T10). T11 y T12 van aparte cuando Gaspar responda o pase la foto. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Sin bloqueos para T1, T3, T4, T5 (con la recomendación de PH2), T7 y T8.
- T2 y T6 esperan PH6/PH7 solo si Gaspar elige otra cosa que la recomendación; T11 y T12 esperan a Gaspar.
- Ningún PR abierto toca `hero_section.tsx`, `sprite.tsx`, `page.tsx` ni el `DESIGN.md` raíz (revisado el 2026-12-13). #107 toca `.claude/design/DESIGN.md`, que es otro archivo.
- #113 agrega headers en `next.config.ts` sin CSP. Cuando llegue la CSP (US-SEC-18, #133), `img-src 'self'` alcanza para esta imagen local; avisar a esa historia.
- #108 y #124 suman `.claude/rules/chakra-ui.md` y `react.md`; este ODD ya los sigue.
- No hay runner de e2e de UI en el repo (`frontend/e2e/` solo tiene `roles-no-leak.mjs`, de roles), así que T9 es verificación manual con capturas (PH8).

## Preguntas abiertas

Cada una ya está aplicada en las tareas con la recomendación. Si Gaspar elige otra cosa, cambia solo esa pieza.

- PH1 (a confirmar por Gaspar): ¿se actualiza `DESIGN.md` para permitir fotos de producto? Recomendación: sí, solo fotos reales de productos Toscana, nunca de stock (T11). `PRODUCT.md` l. 56 dice que hoy no existen fotos reales; sigue siendo cierto hasta que llegue la foto, así que no se toca ahora.
- PH2 (a confirmar por Gaspar): ¿el CTA secundario es "Mis pedidos" o "Pedir por WhatsApp"? Recomendación: "Mis pedidos" (WhatsApp ya tiene el botón flotante).
- PH3 (a confirmar por Gaspar): ¿3 o 4 beneficios? Recomendación: 3 (no hay un cuarto dato verificado).
- PH4 (a confirmar por Gaspar): ¿imagen en arco o blob orgánico? Recomendación: arco.
- PH5 (a confirmar por Gaspar): ¿"Mis pedidos" se muestra a visitantes sin sesión? Recomendación del diseño: sí, como hoy (el layout del portal manda a `/login`).
- PH6 (a confirmar por Gaspar): ¿cómo se ve el placeholder en modo oscuro? Un SVG servido por `next/image` no sigue los tokens. Recomendación: un solo SVG transparente con `_dark={{ filter: "invert(1)" }}` mientras sea placeholder, como la maqueta. La otra opción es un archivo por modo como `BrandLogo`, a costa de una descarga más en el LCP.
- PH7 (a confirmar por Gaspar): el diseño dice que el placeholder pesa menos de 2 KB, pero el isotipo oficial pesa 12,8 KB y `PRODUCT.md` prohíbe redibujarlo. Recomendación: optimizarlo sin redibujar y aceptar el peso que dé.
- PH8 (a confirmar por Gaspar): el diseño pide capturas con Playwright, pero el repo no tiene runner de Playwright para la UI. Recomendación: capturas manuales con `npm run dev` guardadas en `odd/evidence/`, sin dependencia nueva; automatizarlas sería otra historia.

## Preguntas resueltas

- Breakpoint de las dos columnas: el resumen del diseño dice "desde `lg`", pero su tabla por breakpoint, sus criterios de aceptación y la maqueta dicen desde `md` (768px). Se toma `md`.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el diseño de product-designer (Doc y maqueta) y `main` @ c6f2c36. 12 tareas: T1 a T10 en un PR de frontend, T11 y T12 esperan a Gaspar.
