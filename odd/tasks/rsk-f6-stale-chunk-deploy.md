# F6 — Página rota tras deploy (chunk stale) y cache de assets

Objetivo: que tras un deploy el cliente no vea el error crudo de carga de chunk y que los assets con hash se sirvan cacheados, sin que el HTML ni `sw.js` queden cacheados. Frontend únicamente, un solo PR.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `GS-15` (`doing`). Branch: `feature/rsk-f6-stale-chunk-deploy` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f6-stale-chunk-deploy.md`.

## Estado actual (evidencia en origin/main)

- `frontend/src/router/routeFallbacks.tsx:4-18` (`RouteErrorFallback`): muestra `error.message` (el error crudo de importación) y el botón "Reintentar" llama `reset()`. Tras un deploy, el chunk que el HTML viejo referencia ya no existe: `reset()` reintenta el mismo import roto y no recupera.
- `frontend/openship.json:12-39`: la regla de headers manda `Cache-Control: no-cache` para `/(.*)` — todos los archivos, incluidos los assets con hash de `/_next/static/`.
- `frontend/public/sw.js` cachea `/_next/static/` y las navegaciones en runtime (`cache-first` para estáticos, `network-first` para navegaciones). Interactúa con el cache de red: si el SW guarda un chunk viejo, el fallback de chunk stale también puede dispararse por el SW, no solo por el HTML viejo.
- Documentación de OpenShip verificada el 2026-12-29 (`openship.io/docs/reference/openship-json.md`): `routes.headers` es una lista de `{source, headers}` estilo `vercel.json`, pero la documentación no especifica si, cuando varias reglas coinciden, la primera gana, la más específica gana o se fusionan. Pregunta abierta: el implementador debe verificar el comportamiento (docs de routing o prueba contra el deploy) antes de apilar reglas solapadas; si no se puede confirmar, usar fuentes disjuntas (exactas, sin solape) para que el resultado no dependa del orden.

## Specs

- **S1. Detección de import fallido.** `RouteErrorFallback` (y cualquier `ErrorBoundary` de ruta equivalente) detecta un error de carga de chunk/import (patrones de `Failed to fetch dynamically imported module`, `Loading chunk ... failed`, `ChunkLoadError`) y, en vez de mostrar el mensaje crudo, ofrece "Recargar página" (una recarga completa, que pide el HTML nuevo) además de conservar el reintento de ruta como opción secundaria. Un error que no sea de chunk sigue mostrando el mensaje y el reintento actual.
- **S2. Cache de assets.** `frontend/openship.json` deja de mandar `no-cache` a todo: `/_next/static/*` (y otros assets con hash si el build los genera) se sirven `public, max-age=31536000, immutable`; HTML, `sw.js` y las rutas de navegación se revalidan (`no-cache`). Las reglas se escriben disjuntas (sin depender del orden de evaluación) salvo que el comportamiento de solape esté verificado y documentado en el Log.
- **S3. Servicio de trabajo.** Revisar `frontend/public/sw.js`: el cache de `/_next/static/` debe ser coherente con el `immutable` de la red (cache-first es aceptable si el nombre del asset es hashado y el HTML revalida); si el SW puede servir un chunk de una versión anterior, el fallback de S1 es la red de seguridad y debe probarse con un chunk inexistente. No se cambia el modelo de cache del SW salvo que la revisión lo exija y se documente.
- **S4. Tests.** Tests de componente: error de chunk → se muestra "Recargar página" y no el mensaje crudo; error genérico → comportamiento actual. Test de configuración: el `openship.json` no tiene `no-cache` para `/_next/static/*` y sí lo tiene para `sw.js`/HTML. No se requiere un deploy real para cerrar el PR, pero el Log debe decirlo explícitamente (verificación de deploy pendiente).
- **S5. Elyx.** Si el cambio altera una pantalla sincronizada en `odd/elyx/design/sync.json`, actualizar la `.elyx` y hacer `design_sync.py stamp`. `routeFallbacks.tsx` no está listado en `sync.json` al baseline: verificar al implementar; si entra, seguir el flujo.

## Decisiones

- **D1. Recarga completa como recuperación principal** (propuesta del informe). `reset()` solo reintenta el import roto; la recarga pide el HTML nuevo con los hashes actuales.
- **D2. Reglas disjuntas en `openship.json`** (recomendado) hasta verificar el comportamiento de solape de OpenShip. Pendiente: confirmación de docs o prueba; si se verifica que la más específica gana, puede apilarse y documentarse en el Log.
- **D3. `sw.js` se revisa, no se reescribe** (recomendado). Si la revisión muestra que el cache del SW sirve chunks viejos, la corrección mínima se agrega al mismo PR con test; si no, queda como está y se registra en el Log.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f6-stale-chunk-deploy.md`, `odd/briefs/rsk-f6-stale-chunk-deploy.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `GS-15` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `frontend/src/router/routeFallbacks.test.tsx` (o el archivo de tests vigente) | — | Sin tocar producción: error de chunk → se ofrece recarga y no se muestra el mensaje crudo; error genérico → comportamiento actual | Status: OPEN |
| T2 | Fallback + cache | `frontend/src/router/routeFallbacks.tsx`, `frontend/openship.json`, `frontend/public/sw.js` solo si la revisión de S3 lo exige | T1 | T1 verde; `openship.json` con `immutable` para `/_next/static/*` y revalidación para HTML/`sw.js`; suite frontend (`npm test`, `npx tsc --noEmit`, `npx eslint src`) verde | Status: OPEN |
| T3 | Log de verificación | `odd/tasks/rsk-f6-stale-chunk-deploy.md` (Log) | T2 | Decisión de S3 y del solape de headers registrada; verificación de deploy real marcada como pendiente si no se hizo | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f6-stale-chunk-deploy`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Parallelismo: F6 no toca backend ni archivos de pago; corre en paralelo con F1–F5.

## Log

- L1 (2026-12-29): hallazgo auditado: fallback crudo con `reset()` en `routeFallbacks.tsx:4-18`; `no-cache` global en `openship.json:12-39`; `sw.js` cachea `/_next/static/` y navegaciones. Documentación de OpenShip consultada: no especifica el comportamiento cuando varias reglas de headers coinciden. ODD y brief creados; Kanvas `GS-15` en `doing`.
