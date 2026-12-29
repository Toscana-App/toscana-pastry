# F6 — Página rota tras deploy (chunk stale) y cache de assets

Objetivo: que tras un deploy el cliente no vea el error crudo de carga de chunk y que los assets con hash se sirvan cacheados, sin que el HTML ni `sw.js` queden cacheados. Frontend únicamente, un solo PR.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `GS-15` (`doing`). Branch: `feature/rsk-f6-stale-chunk-deploy` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f6-stale-chunk-deploy.md`.

## Estado actual (evidencia en origin/main)

- `frontend/src/router/routeFallbacks.tsx:4-18` (`RouteErrorFallback`): muestra `error.message` (el error crudo de importación) y el botón "Reintentar" llama `reset()`. Tras un deploy, el chunk que el HTML viejo referencia ya no existe: `reset()` reintenta el mismo import roto y no recupera.
- `frontend/openship.json:12-39`: `Cache-Control: no-cache` para `/(.*)`, incluidos los assets con hash. El build es Vite y los emite en `dist/assets/` (`/assets/*`). La misma regla lleva los headers de seguridad (HSTS, nosniff, X-Frame-Options, etc.).
- `routes.spaFallback: true`: según la documentación de OpenShip, una ruta estática inexistente devuelve `index.html`. Un chunk viejo puede responder HTML con 200 en vez de 404.
- `frontend/public/sw.js:37` solo trata como estático `/_next/static/`, resto de Next.js que ya no existe: hoy el SW **no** cachea los chunks de Vite. Sí cachea imágenes por extensión, incluso respuestas 404.
- Documentación de OpenShip verificada el 2026-12-29 (`openship.io/docs/reference/openship-json.md`): `routes.headers` es una lista de `{source, headers}` estilo `vercel.json`, pero la documentación no especifica si, cuando varias reglas coinciden, la primera gana, la más específica gana o se fusionan. Pregunta abierta: el implementador debe verificar el comportamiento (docs de routing o prueba contra el deploy) antes de apilar reglas solapadas; si no se puede confirmar, usar fuentes disjuntas (exactas, sin solape) para que el resultado no dependa del orden.

## Specs

- **S1. Detección de import fallido.** `RouteErrorFallback` (y cualquier `ErrorBoundary` de ruta equivalente) detecta un error de carga de chunk/import (evento `vite:preloadError` y los mensajes de Chrome, Firefox y Safari, incluido el de MIME type cuando el chunk vuelve como HTML; confirmar los textos, no asumir los de webpack) y, en vez de mostrar el mensaje crudo, ofrece "Recargar página" (una recarga completa, que pide el HTML nuevo) además de conservar el reintento de ruta como opción secundaria. Un error que no sea de chunk sigue mostrando el mensaje y el reintento actual.
- **S2. Cache de assets.** `/assets/*` → `public, max-age=31536000, immutable`; HTML, `sw.js` y archivos sin hash de `public/` → `no-cache`. Todas las respuestas conservan los headers de seguridad actuales: con reglas disjuntas hay que repetirlos en cada una. **Riesgo a resolver antes de activar `immutable`:** con `spaFallback`, un `/assets/*` inexistente puede devolver `index.html` y quedar guardado un año bajo la URL de un chunk. Verificar qué devuelve OpenShip y si aplica el header por ruta. Si no se puede verificar o evitar, entregar solo S1 y dejar el cache como pendiente en el Log.
- **S3. Service worker.** Quitar la condición muerta `/_next/static/`. No agregar `/assets/` al cache del SW: alcanza con el cache HTTP y evita guardar HTML como si fuera un chunk.
- **S4. Tests.** Tests de componente: error de chunk → se muestra "Recargar página" y no el mensaje crudo; error genérico → comportamiento actual. Test de configuración: el `openship.json` no tiene `no-cache` para `/assets/*` y sí lo tiene para `sw.js`/HTML. No se requiere un deploy real para cerrar el PR, pero el Log debe decirlo explícitamente (verificación de deploy pendiente).
- **S5. Elyx.** Si el cambio altera una pantalla sincronizada en `odd/elyx/design/sync.json`, actualizar la `.elyx` y hacer `design_sync.py stamp`. `routeFallbacks.tsx` no está listado en `sync.json` al baseline: verificar al implementar; si entra, seguir el flujo.

## Decisiones

- **D1. Recarga completa como recuperación principal** (propuesta del informe). `reset()` solo reintenta el import roto; la recarga pide el HTML nuevo con los hashes actuales.
- **D2. Reglas disjuntas en `openship.json`** (recomendado) hasta verificar el comportamiento de solape de OpenShip. Pendiente: confirmación de docs o prueba; si se verifica que la más específica gana, puede apilarse y documentarse en el Log.
- **D3. `sw.js`: solo se quita la condición muerta** (S3).

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f6-stale-chunk-deploy.md`, `odd/briefs/rsk-f6-stale-chunk-deploy.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `GS-15` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `frontend/src/router/routeFallbacks.test.tsx` (o el archivo de tests vigente) | — | Sin tocar producción: error de chunk → se ofrece recarga y no se muestra el mensaje crudo; error genérico → comportamiento actual | Status: OPEN |
| T2 | Fallback + cache | `frontend/src/router/routeFallbacks.tsx`, `frontend/openship.json`, `frontend/public/sw.js` (S3) | T1 | T1 verde; `openship.json` con `immutable` para `/assets/*` y revalidación para HTML/`sw.js`; suite frontend (`npm test`, `npx tsc --noEmit`, `npx eslint src`) verde | Status: OPEN |
| T3 | Log de verificación | `odd/tasks/rsk-f6-stale-chunk-deploy.md` (Log) | T2 | Decisión de S3 y del solape de headers registrada; verificación de deploy real marcada como pendiente si no se hizo | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f6-stale-chunk-deploy`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Parallelismo: F6 no toca backend ni archivos de pago; corre en paralelo con F1–F5.

## Log

- L1 (2026-12-29): hallazgo auditado: fallback crudo con `reset()` en `routeFallbacks.tsx:4-18`; `no-cache` global en `openship.json:12-39`; `sw.js` cachea `/_next/static/` y navegaciones. Documentación de OpenShip consultada: no especifica el comportamiento cuando varias reglas de headers coinciden. ODD y brief creados; Kanvas `GS-15` en `doing`.
- L2 (2026-12-29, revisión de Hermesito): El ODD original usaba rutas de Next.js (`/_next/static/`), tomadas de una línea muerta de `sw.js`; el build es Vite. Agregado el riesgo de `immutable` + `spaFallback` y la obligación de conservar los headers de seguridad.
