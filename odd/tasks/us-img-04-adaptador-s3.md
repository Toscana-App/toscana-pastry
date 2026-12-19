# US-IMG-04 — Adaptador S3 compatible con Garage (storage exclusivo de imágenes)

Objetivo: que las fotos de producto vivan en un bucket exclusivo de Garage self-hosted (API S3) en vez del disco del servidor de la app, cambiando solo configuración. DI1 cerrada por Gaspar (2026-12-13): "vamos por la opción de garage self-hosted". El adaptador apunta a cualquier endpoint S3 compatible configurable; Garage es el de producción.
Branch: sugerida `feat/us-img-04-s3-storage`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend); `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build` (frontend, solo si cambia la config).
Capas: backend, infra, docs (y frontend solo por config). Esfuerzo: M.

## Historia

COMO dueño de Toscana
QUIERO que las fotos estén en un storage exclusivo para imágenes
PARA que no ocupen el servidor de la app y se sirvan desde un dominio propio de imágenes.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (secciones "Backend" (`S3ImageStorage`), "Servido", "Riesgos y bordes", "Tests" y "US-IMG-04").
- Idea original de Gaspar (citada por principal-engineer): imágenes "guardadas desde un storage exclusivo para guardar imagenes".
- Gaspar en el canal (2026-12-13): "el objetivo es integrar la web en amplify" y "vamos por la opción de garage self-hosted".
- Documentación de Garage (leída el 2026-12-13): https://garagehq.deuxfleurs.fr/documentation/reference-manual/s3-compatibility/, https://garagehq.deuxfleurs.fr/documentation/reference-manual/configuration/ y https://garagehq.deuxfleurs.fr/documentation/cookbook/exposing-websites/. De ahí: path-style siempre funciona; el cliente tiene que usar la misma región que `s3_region` del servidor; firma v4 sí, v2 no; no hay ACL ni bucket policies (los permisos son por access key y bucket); lo público se sirve por el endpoint web (puerto 3902 por defecto) con `garage bucket website --allow`, y ese endpoint elige el bucket por el header `Host`; los endpoints no implementados responden 501.
- Puerto `ImageStorage` y config `IMAGE_STORAGE` de US-IMG-01; `imageConfig.ts` de US-IMG-03.
- `backend/uv.lock` en `main` (c6f2c36): no tiene `boto3` ni `moto`.

## Specs

- S1. `S3ImageStorage` en `backend/src/data/storage/s3_image_storage.py`: `boto3` dentro de `anyio.to_thread`; cliente con `endpoint_url`, región y estilo de direccionamiento tomados de la config (path-style por defecto, firma v4); `put` con `ContentType` explícito y `CacheControl: public, max-age=31536000, immutable`, sin parámetros de ACL (Garage no los implementa); `delete` idempotente; `public_url` = `MEDIA_PUBLIC_BASE_URL` + `/` + clave (dominio público de las fotos, no la URL de la API S3).
- S2. Config: `IMAGE_STORAGE=s3` habilitado; endpoint de la API S3, región, estilo de direccionamiento, bucket y credenciales por variables de entorno del backend (nombres finales los fija la arquitectura; la región no tiene default en el código, se carga la que tenga `s3_region` en Garage). `validate_for_startup` falla en prod con `s3` si falta cualquiera de ellas o `MEDIA_PUBLIC_BASE_URL`, nombrando cuál. Las credenciales nunca van en variables `NEXT_PUBLIC_*`.
- S3. Una access key de Garage con lectura y escritura solo sobre ese bucket. El público lee las fotos únicamente por el endpoint web de Garage (sin listado de directorios); la API S3 no se publica salvo que DI16 lo pida. `Cache-Control` y `nosniff` tienen que llegar al navegador: si Garage no devuelve los que se guardaron, los pone el proxy o el CDN de adelante (DI14).
- S4. Front (AWS Amplify): el dominio público de las fotos entra por `NEXT_PUBLIC_MEDIA_BASE_URL` (US-IMG-03) como variable de entorno de Amplify, y `remotePatterns` se arma con ese host exacto; sin cambios de código, solo se agrega el caso al test de config.
- S5. Dev y CI siguen con `IMAGE_STORAGE=local`; los tests de S3 usan `moto`. No hace falta Garage para desarrollar; la prueba contra un Garage real es manual (T8).
- S6. Fuera de alcance: mover las fotos existentes (US-IMG-05), transformaciones del CDN (DI2 recomienda el optimizador de Next), comprobantes de transferencia (privados, nunca a un bucket público).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (deps) | `boto3` en dependencias y `moto` en dev | `backend/pyproject.toml`, `backend/uv.lock` | — | `uv sync --frozen` instala ambos; `moto` solo en el grupo `dev`; escaneo de dependencias de CI sin vulnerabilidades altas | done |
| T2 | backend (data) | `S3ImageStorage` (S1) | `backend/src/data/storage/s3_image_storage.py` (nuevo) | T1, US-IMG-01 | La suite de contrato de US-IMG-01 (T2) pasa también contra S3 con `moto` en modo server; el cliente usa el `endpoint_url`, la región y el estilo de la config (test con path-style); el objeto guardado tiene `Content-Type` y `Cache-Control` de S1; ninguna llamada manda ACL; claves inválidas → `ValueError` sin llamar a la red | done |
| T3 | backend (config) | `IMAGE_STORAGE=s3` y validación de arranque (S2) | `backend/src/core/config.py`, `backend/src/api/v1/products/dependencies.py`, `backend/tests/unit/test_startup_config.py`, `backend/.env.example` | T2 | Unit: prod con `s3` y una variable faltante (endpoint, región, bucket, credenciales o `MEDIA_PUBLIC_BASE_URL`) → falla nombrándola; con todas → arranca; `get_image_storage()` devuelve `S3ImageStorage` con `s3`; `.env.example` solo con nombres | done |
| T4 | frontend (config) | Dominio del bucket en `remotePatterns` (S4) | `frontend/src/lib/imageConfig.test.ts` | US-IMG-03 | Unit: `NEXT_PUBLIC_MEDIA_BASE_URL=https://<dominio de fotos>` → un patrón con ese host exacto y `pathname` `/products/**`; ningún comodín | done (frontend) |
| T5 | docs/infra | Guía de Garage en producción | `docs/specs/p12_product_media.md` (sección nueva "Storage en producción") | D1 (para el camino de DI16) | Paso a paso según las respuestas: crear el bucket con el nombre que pida el endpoint web, `garage bucket website --allow`, access key limitada al bucket, cómo se publica el endpoint web, cómo llega el backend a la API S3, variables a cargar en el backend y en Amplify, chequeo con `curl` de `Cache-Control` y `nosniff` en una foto, backups y cómo volver a `local` | done (lo de D1 queda marcado) |
| T6 | infra (Gaspar) | Garage, bucket, key y publicación | — (fuera del repo, homelab) | T5 | Lo hace Gaspar: levantar Garage, crear el bucket y la access key, habilitar el endpoint web, publicarlo con el dominio elegido y cargar las variables en el backend y en Amplify. Nadie más crea cuentas ni carga credenciales | blocked |
| T8 | backend (verificación) | Prueba manual contra un Garage real | — (fuera de CI) | T2, T3 | Quien implementa corre la suite de contrato de S3 contra un Garage local en contenedor (endpoint, región y key propios) y deja el resultado en el Log: put, get por el endpoint web, delete y `Cache-Control` devuelto. Si algo responde 501, se anota y se ajusta T2 | done |
| T7 | gate | Puerta final del PR | — | T1 a T5, T8 | `uv run pytest -q` verde con los tests de `moto`; si hubo T4, front verde; ningún secreto en el diff | in progress |

## DoD

- [x] TDD por tarea; contrato de storage verde contra InMemory, Local y S3 (moto).
- [x] Ninguna credencial en el repo ni en variables `NEXT_PUBLIC_*`.
- [x] Arranque fail-closed con config de S3 incompleta (en cualquier entorno con `IMAGE_STORAGE=s3`).
- [ ] Guía de Garage (T5) revisada por Gaspar.
- [x] Prueba contra Garage real (T8) anotada en el Log.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- T1 a T4 y T8 pueden arrancar con US-IMG-01 mergeada; T5 solo espera D1 para escribir el camino de DI16; T6 es de Gaspar.
- US-IMG-01 mergeada (puerto y config). US-IMG-03 mergeada para T4.
- Choques: `core/config.py`, `.env.example` y `test_startup_config.py` con #118, #136 y #139; `pyproject.toml`/`uv.lock` con #113.
- US-SEC-21 (backups, #133): las fotos quedan en Garage, fuera del backup del servidor de la app; DI17 define su backup y hay que avisar a esa historia.

## Preguntas abiertas

- DI1 (cerrada 2026-12-13, Gaspar: "vamos por la opción de garage self-hosted"): Garage self-hosted, API S3.
- D1 (en parte respondida): el front va a AWS Amplify ("el objetivo es integrar la web en amplify"). Falta dónde corre el backend FastAPI, que define DI16.
- DI14 (cerrada 2026-12-13, Gaspar: "Todas como recomendás"): ¿cómo se publica el endpoint web de Garage? Decisión: un túnel de Cloudflare (`cloudflared`) a un hostname propio, sin abrir puertos del router; Cloudflare pone TLS, cachea las fotos (son inmutables) y puede agregar `nosniff` y `Cache-Control` si Garage no los devuelve.
- DI15 (cerrada 2026-12-13, Gaspar: "Todas como recomendás"): ¿qué dominio usan las fotos? Decisión: un subdominio del dominio de la tienda solo para imágenes, y el bucket con ese mismo nombre, porque el endpoint web de Garage elige el bucket por el `Host` (sin `root_domain`). Ese hostname es `MEDIA_PUBLIC_BASE_URL` y `NEXT_PUBLIC_MEDIA_BASE_URL`.
- DI16 (cerrada 2026-12-13, Gaspar: "Todas como recomendás"; qué rama aplica depende de D1): ¿cómo llega el backend a la API S3 de Garage? Decisión: por red privada (misma red o Tailscale) sin publicar la API S3; si el backend corre fuera de esa red, publicarla con un hostname aparte detrás del mismo túnel y con la key limitada al bucket.
- Config de S3 (cerrada 2026-12-13, Gaspar: "Dejalas así"): con `IMAGE_STORAGE=s3` el arranque falla en cualquier entorno si falta una variable, y `S3_REGION` no tiene default.
- DI17 (cerrada 2026-12-13, Gaspar: "Todas como recomendás"): ¿backup de las fotos? Decisión: una copia periódica del bucket a otro disco (por ejemplo el NAS) con `rclone`, porque un Garage de un solo nodo no tiene réplica; queda dentro de US-SEC-21.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 7 tareas; espera DI1 y D1. T6 es de Gaspar.
- L2 (2026-12-13): Gaspar eligió Garage self-hosted (DI1) y el front va a Amplify. La US deja de ser condicional: adaptador S3 con endpoint, región y path-style configurables, sin ACL; nueva T8 (prueba manual contra Garage); T5 y T6 pasan a Garage. Nuevas DI14 a DI17 para lo que no está definido (publicación, dominio, acceso del backend, backups).
- L3 (2026-12-13): Gaspar aceptó las recomendaciones de DI14 a DI17 ("Todas como recomendás"): túnel de Cloudflare, subdominio de la tienda con el bucket del mismo nombre, red privada hacia la API S3 y backup con rclone al NAS. DI16 sigue atada a D1 (dónde corre el backend).
- L4 (2026-12-13, backend-developer): implementado en `feat/us-img-04-s3-storage` (PR #147, con T4 de frontend). Gaspar aprobó `boto3` y `moto` solo en dev ("Sí a las tres"). T1 `boto3` 1.44 y `moto[s3,server]` 5.2. T2 `S3ImageStorage` + `build_s3_client` (sigv4, path por defecto); la suite de contrato corre también contra moto en modo server: `Content-Type`, `Cache-Control` inmutable, sin ACL pública, URL path-style. T3 `IMAGE_STORAGE=s3` con `S3_ENDPOINT_URL`, `S3_REGION` (sin default), `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_ADDRESSING_STYLE` (`path`); si falta alguna, el arranque falla nombrándola, en cualquier entorno. T5 guía en `p12_product_media.md`.
- L5 (2026-12-13, T8): Garage `dxflrs/garage:v2.6.0` en contenedor local, un nodo, `s3_region = "garage"`, bucket `fotos.tienda.test` con `website --allow` y una key con `--read --write` solo sobre ese bucket. Con el adaptador real: put OK (`Content-Type: image/webp`, `Cache-Control: public, max-age=31536000, immutable`); GET por el endpoint web con `Host: fotos.tienda.test` → 200 con los mismos bytes, los dos headers y `ETag` (`If-None-Match` → 304); `/` y `products/` → 404 (sin listado); otro `Host` → 404; GET anónimo a la API S3 → 403; delete dos veces sin error y después 404; clave insegura rechazada antes de llamar a Garage. Ningún 501 en lo que usa el adaptador (`PutObjectAcl` sí da 501 `NotImplemented`, y el adaptador no lo usa). Hallazgos para la guía: el endpoint web **no** manda `X-Content-Type-Options: nosniff` (lo agrega Cloudflare, DI14); con `[::]` en un host sin IPv6 Garage se cae al arrancar (usar `0.0.0.0`); hace falta `layout assign` + `layout apply` antes de crear el bucket.
- L6 (2026-12-14, backend-developer): ajustes de la revisión de code-reviewer en #147 (Gaspar: "Sí, pasalas"). Cliente S3 con `connect_timeout` 5 s, `read_timeout` 30 s y `retries={"max_attempts": 3, "mode": "standard"}`. Los adaptadores convierten errores de S3 o de disco en `ImageStorageUnavailable` (dominio) y la subida responde `503` con detail en español, sin tocar la fila ni la foto anterior. `/media` se monta solo con `IMAGE_STORAGE=local`. Config de S3 confirmada por Gaspar ("Dejalas así").
