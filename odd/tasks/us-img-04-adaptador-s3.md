# US-IMG-04 — Adaptador S3 compatible (storage exclusivo de imágenes)

Objetivo: que las fotos de producto puedan vivir en un bucket exclusivo (recomendado Cloudflare R2, API S3) en vez del disco del servidor, cambiando solo configuración. **Solo se hace si DI1 = bucket.** Si Gaspar elige el volumen local servido por Caddy, esta US se cierra sin código.
Branch: sugerida `feat/us-img-04-s3-storage`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend); `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build` (frontend, solo si cambia la config).
Capas: backend, infra, docs (y frontend solo por config). Esfuerzo: M.

## Historia

COMO dueño de Toscana
QUIERO que las fotos estén en un storage exclusivo para imágenes
PARA que no ocupen el servidor de la app y se sirvan rápido desde un CDN.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (secciones "Backend" (`S3ImageStorage`), "Servido", "Riesgos y bordes", "Tests" y "US-IMG-04").
- Idea original de Gaspar (citada por principal-engineer): imágenes "guardadas desde un storage exclusivo para guardar imagenes".
- Puerto `ImageStorage` y config `IMAGE_STORAGE` de US-IMG-01; `imageConfig.ts` de US-IMG-03.
- `backend/uv.lock` en `main` (c6f2c36): no tiene `boto3` ni `moto`.

## Specs

- S1. `S3ImageStorage` en `backend/src/data/storage/s3_image_storage.py`: `boto3` dentro de `anyio.to_thread`; `put` con `ContentType` explícito y `CacheControl: public, max-age=31536000, immutable`; `delete` idempotente; `public_url` = `MEDIA_PUBLIC_BASE_URL` + `/` + clave (dominio propio del bucket, no la URL del proveedor).
- S2. Config: `IMAGE_STORAGE=s3` habilitado; endpoint, bucket y credenciales por variables de entorno del backend (nombres finales los fija la arquitectura). `validate_for_startup` falla en prod con `s3` si falta cualquiera de ellas o `MEDIA_PUBLIC_BASE_URL`, nombrando cuál. Las credenciales nunca van en variables `NEXT_PUBLIC_*`.
- S3. Credenciales con permiso de lectura y escritura solo sobre ese bucket. Bucket sin listado público; `nosniff` por reglas del CDN.
- S4. Front: el dominio del bucket entra por `NEXT_PUBLIC_MEDIA_BASE_URL` (US-IMG-03), sin cambios de código; solo se agrega el caso al test de config.
- S5. Dev y tests siguen con `IMAGE_STORAGE=local`; no hace falta cuenta de R2 ni MinIO para desarrollar.
- S6. Fuera de alcance: mover las fotos existentes (US-IMG-05), transformaciones del CDN (DI2 recomienda el optimizador de Next), comprobantes de transferencia (privados, nunca a un bucket público).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (deps) | `boto3` en dependencias y `moto` en dev | `backend/pyproject.toml`, `backend/uv.lock` | DI1 | `uv sync --frozen` instala ambos; `moto` solo en el grupo `dev`; escaneo de dependencias de CI sin vulnerabilidades altas | pending |
| T2 | backend (data) | `S3ImageStorage` (S1) | `backend/src/data/storage/s3_image_storage.py` (nuevo) | T1, US-IMG-01 | La suite de contrato de US-IMG-01 (T2) pasa también contra S3 con `moto` en modo server; el objeto guardado tiene `Content-Type` y `Cache-Control` de S1; claves inválidas → `ValueError` sin llamar a la red | pending |
| T3 | backend (config) | `IMAGE_STORAGE=s3` y validación de arranque (S2) | `backend/src/core/config.py`, `backend/src/api/v1/products/dependencies.py`, `backend/tests/unit/test_startup_config.py`, `backend/.env.example` | T2 | Unit: prod con `s3` y una variable faltante → falla nombrándola; con todas → arranca; `get_image_storage()` devuelve `S3ImageStorage` con `s3`; `.env.example` solo con nombres | pending |
| T4 | frontend (config) | Dominio del bucket en `remotePatterns` (S4) | `frontend/src/lib/imageConfig.test.ts` | US-IMG-03 | Unit: `NEXT_PUBLIC_MEDIA_BASE_URL=https://img.<dominio>` → un patrón con ese host exacto y `pathname` `/products/**`; ningún comodín | pending |
| T5 | docs/infra | Alta del bucket y del dominio | `docs/specs/p12_product_media.md` (sección nueva "Storage en producción") | DI1, D1 | Paso a paso: crear bucket, dominio propio, token limitado al bucket, sin listado, `nosniff`, variables a cargar en el servidor y cómo volver a `local` | pending |
| T6 | infra (Gaspar) | Cuenta, bucket, dominio y token | — (fuera del repo) | T5, DI1 | Lo hace Gaspar: crear la cuenta y el bucket, apuntar el dominio y generar el token. Nadie más crea cuentas ni carga credenciales | blocked |
| T7 | gate | Puerta final del PR | — | T1 a T5 | `uv run pytest -q` verde con los tests de `moto`; si hubo T4, front verde; ningún secreto en el diff | pending |

## DoD

- [ ] TDD por tarea; contrato de storage verde contra InMemory, Local y S3 (moto).
- [ ] Ninguna credencial en el repo ni en variables `NEXT_PUBLIC_*`.
- [ ] Arranque en prod fail-closed con config incompleta.
- [ ] Doc de alta (T5) revisado por Gaspar.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- DI1 (y D1, cómo corre producción). Sin respuesta, esta US no arranca.
- US-IMG-01 mergeada (puerto y config). US-IMG-03 mergeada para T4.
- Choques: `core/config.py`, `.env.example` y `test_startup_config.py` con #118, #136 y #139; `pyproject.toml`/`uv.lock` con #113.
- US-SEC-21 (backups, #133): si las fotos van al bucket, el backup del servidor ya no las cubre; avisar a esa historia.

## Preguntas abiertas

- DI1 (a confirmar por Gaspar): ¿dónde viven las fotos en prod? a) volumen dedicado servido por Caddy; b) Cloudflare R2 con dominio propio; c) otro S3. Recomendación del diseño: b) si querés el storage exclusivo; a) es válido y más simple si prod es un único servidor con backups. Depende de D1.
- D1 (a confirmar por Gaspar, viene de backlogs anteriores): cómo corre producción.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 7 tareas; espera DI1 y D1. T6 es de Gaspar.
