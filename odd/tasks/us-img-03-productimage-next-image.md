# US-IMG-03 — `ProductImage` sobre next/image en las tres pantallas

Objetivo: que las fotos de producto pasen por `next/image` (carga diferida, `srcset`/`sizes`, WebP/AVIF del optimizador de Next) en vez del `Image` de Chakra, que hoy baja el original aunque se muestre a 40 px. Sin librería nueva.
Branch: sugerida `feat/us-img-03-product-image`. Delivery: ask-on-risk. Runners (desde `frontend/`): `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`; Lighthouse en CI.
Capas: frontend, docs. Esfuerzo: S/M.

## Historia

COMO cliente o negocio que mira la tienda desde el teléfono
QUIERO que las fotos de los productos carguen rápido y al tamaño justo
PARA ver el catálogo sin esperar ni gastar datos de más.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (secciones "Evaluación", "Next 16: detalles que cambian el diseño", "Frontend" y "US-IMG-03"). Conclusión del diseño: no sumar librería de carga async; `next/image` ya hace carga diferida, `srcset`/`sizes`, WebP/AVIF y placeholder (DI2 = optimizador de Next).
- Código verificado en `main` (c6f2c36), bajo `frontend/`:
  - `src/components/catalog/ProductsCatalog.tsx` l. 349: `Image` de Chakra 40×40, `loading="lazy"`; sin imagen deja la caja `bg.muted` vacía.
  - `src/components/portal/ProductStoreDetail.tsx` l. 116: `Image` de Chakra 352×352, `aspectRatio="1"`; sin imagen, caja `bg.muted` con borde.
  - `src/modules/products/components/ProductDetailPage.tsx` l. 299: `Image` de Chakra 160×160 (admin); sin imagen, texto "Sin imagen cargada.".
  - `src/components/layout/BrandLogo.tsx`: patrón ya usado de `Box asChild` + `next/image`.
  - `next.config.ts`: sin bloque `images`. Next 16.4.6 (`package.json`).
  - `src/lib/api.ts`: `API_BASE_URL` desde `NEXT_PUBLIC_API_URL` con fallback a `http://localhost:8000/api/v1`.
  - `public/sw.js`: cachea con cache-first todo lo que termina en extensión de imagen; las URLs `/_next/image?...` no tienen extensión, así que no entran en esa caché.
  - CI: el job de Lighthouse levanta solo el front (sin API), así que no pide fotos de producto.
- PR #113 (sin mergear) agrega `headers()` con security headers a `next.config.ts`, sin CSP.

## Specs

- S1. `frontend/src/components/media/ProductImage.tsx`: envuelve `next/image` con `Image asChild` de Chakra para los estilos; props `src: string | null`, `alt`, `sizes`, tamaño o `fill`, y `fallback` (lo que se muestra sin imagen, DI10). Sin `priority`/`preload` (ninguna de estas fotos es LCP).
- S2. Reemplazos, cada uno con el `sizes` del diseño: `ProductsCatalog` `sizes="40px"`; `ProductStoreDetail` `sizes="(min-width: 48em) 352px, 100vw"`; `ProductDetailPage` `sizes="160px"`. Mismos `alt` que hoy (`Imagen de <nombre>`) y mismo estado sin imagen que hoy (DI10).
- S3. Bloque `images` en `next.config.ts`, armado por una función pura en `frontend/src/lib/imageConfig.ts` (testeable):
  - `remotePatterns` desde `NEXT_PUBLIC_MEDIA_BASE_URL` (protocolo, host, puerto y `pathname` = ruta base + `/products/**`), sin comodines de host. En dev, si falta, `http://localhost:8000/media` (igual que el default del backend en US-IMG-01).
  - `minimumCacheTTL: 2592000` (30 días; las claves son versionadas).
  - `dangerouslyAllowLocalIP: true` solo si `NEXT_IMAGES_ALLOW_LOCAL_IP=1` (dev); nunca por `NODE_ENV`.
  - Se suma al `headers()` de #113 sin pisarlo.
- S4. CSP: con todas las fotos por `/_next/image`, `img-src 'self' data: blob:` alcanza. Avisar a US-SEC-18 (#133); no es parte de este PR.
- S5. Fuera de alcance: hero (queda en `public/` y lo maneja #137; el cambio de `priority` a `preload` también va en #137), placeholder borroso (US-IMG-06), dominio del bucket (US-IMG-04).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | frontend (config) | Config de imágenes en función pura (S3) | `src/lib/imageConfig.ts` (nuevo), `src/lib/imageConfig.test.ts` (nuevo), `next.config.ts` | — | Unit: `https://img.example.com/media` → un solo patrón `{protocol:"https", hostname:"img.example.com", pathname:"/media/products/**"}`; con puerto lo incluye; sin variable → patrón de `localhost:8000`; `dangerouslyAllowLocalIP` es `false` con `NODE_ENV=production` y sin `NEXT_IMAGES_ALLOW_LOCAL_IP`, y `true` solo con esa variable en `1`; `minimumCacheTTL` 2592000; el `headers()` existente sigue | pending |
| T2 | frontend | Componente `ProductImage` (S1) | `src/components/media/ProductImage.tsx` (nuevo), `ProductImage.test.tsx` (nuevo) | T1, DI10 | Unit: con `src` renderiza un `img` de `next/image` con el `alt` y el `sizes` recibidos y `loading="lazy"`; con `src=null` renderiza el `fallback` y ningún `img`; sin hex ni `fontFamily` | pending |
| T3 | frontend | Catálogo de la tienda (S2) | `src/components/catalog/ProductsCatalog.tsx`, `ProductsCatalog.test.tsx` | T2 | Test: la miniatura usa `ProductImage` con `sizes="40px"` y `alt` "Imagen de <nombre>"; sin imagen, la caja vacía de hoy; tests existentes verdes | pending |
| T4 | frontend | Detalle de tienda (S2) | `src/components/portal/ProductStoreDetail.tsx`, `ProductStoreDetail.test.tsx` | T2 | Test: `ProductImage` con `sizes="(min-width: 48em) 352px, 100vw"`, cuadrada, borde redondeado; sin imagen, la caja `bg.muted` de hoy; tests existentes verdes | pending |
| T5 | frontend | Detalle del admin (S2) | `src/modules/products/components/ProductDetailPage.tsx` y su test | T2 | Test: `ProductImage` con `sizes="160px"`; sin imagen, "Sin imagen cargada."; el uploader y "Quitar imagen" sin cambios | pending |
| T6 | frontend (QA) | Verificación de red | `odd/evidence/us-img-03-network.png` (captura) | T3 a T5, US-IMG-01 | Con backend y front en dev (`NEXT_IMAGES_ALLOW_LOCAL_IP=1`): en la tienda y en el admin las fotos se piden por `/_next/image?url=...&w=` con `w` acorde al `sizes` (≤ 2× el ancho mostrado) y nunca se pide el original de `/media`. Verificación manual con DevTools (DI11) | pending |
| T7 | docs | Variables nuevas documentadas | `frontend/README.md` | T1 | Lista `NEXT_PUBLIC_MEDIA_BASE_URL` y `NEXT_IMAGES_ALLOW_LOCAL_IP` (solo dev, nunca en prod) | pending |
| T8 | gate | Puerta final del PR | — | T1 a T7 | `npx eslint src`, `npx tsc --noEmit`, `npm test` y `npm run build` verdes; Lighthouse de CI en `/` con performance ≥ 0,8 y accesibilidad ≥ 0,9 | pending |

## DoD

- [ ] TDD por tarea.
- [ ] Ninguna foto de producto usa el `Image` de Chakra con `src` directo.
- [ ] `dangerouslyAllowLocalIP` apagado en prod, verificado por test (T1).
- [ ] Captura de T6 en `odd/evidence/` y enlazada en el PR.
- [ ] Lint, tipos, tests, build y Lighthouse verdes.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- US-IMG-01 mergeada: el optimizador de Next necesita `image_url` absoluta (una ruta `/media/...` relativa no la sirve Next). Puede ir en paralelo con US-IMG-02.
- Choques: `next.config.ts` con #113 (headers); `ProductsCatalog.tsx` y `ProductStoreDetail.tsx` (y sus tests) con #128 y #129 (sabores en la tienda); `ProductDetailPage.tsx` con #126 y #131. Ir después de esos merges o rebasear.
- US-SEC-18 (CSP, #133): avisar que `img-src 'self' data: blob:` alcanza para estas fotos.
- No hay runner de e2e de UI en el repo (`frontend/e2e/` solo tiene el chequeo de roles), por eso T6 es manual.

## Preguntas abiertas

- DI2 (a confirmar por Gaspar): ¿quién optimiza? Recomendación del diseño: el optimizador de Next (aplicada).
- DI10 (a confirmar por Gaspar): el diseño habla de un "placeholder de marca" cuando no hay foto, pero no lo define. Recomendación: mantener el estado sin foto que tiene hoy cada pantalla (`fallback`) hasta que product-designer defina el placeholder; cambiarlo después es una línea por pantalla.
- DI11 (a confirmar por Gaspar): el diseño pide un e2e que verifique que se pide `/_next/image` y no el original, pero no hay runner de e2e de UI. Recomendación: verificación manual con captura (T6), sin dependencia nueva.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 8 tareas en un PR de frontend; DI2, DI10 y DI11 con recomendación aplicada.
