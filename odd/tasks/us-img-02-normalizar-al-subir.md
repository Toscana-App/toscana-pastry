# US-IMG-02 — Normalizar la foto al subirla

Objetivo: que toda foto de producto se guarde re-encodeada a WebP calidad 85, con el lado mayor en 2048 px como máximo, sin metadatos (EXIF, XMP, GPS), con la orientación corregida y con un tope de píxeles contra "bombas" de descompresión. Así un PNG de alta resolución deja de llegar tal cual a la tienda.
Branch: sugerida `feat/us-img-02-normalizar`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (desde `backend/`); si cambia el texto del admin (T5), `npx eslint src`, `npx tsc --noEmit`, `npm test` (desde `frontend/`).
Capas: backend, frontend (una línea de texto, solo si cambia DI4), docs. Esfuerzo: M.

## Historia

COMO administradora de Toscana
QUIERO subir la foto que tengo (aunque sea un PNG grande o una foto del celular)
PARA que la tienda la muestre liviana, derecha y sin datos de ubicación.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (secciones "Normalización", "Riesgos y bordes", "Tests" y "US-IMG-02").
- `docs/specs/p12_product_media.md` y `docs/specs/security.md` §16.
- Código verificado en `main` (c6f2c36):
  - `backend/src/api/v1/products/image_service.py`: `validate_image` (magic bytes, `MAX_IMAGE_BYTES = 5 MB`, mínimo 200×200 leído del header, sin decodificar).
  - `backend/pyproject.toml` y `backend/uv.lock`: Pillow no está (tampoco como dependencia transitiva); `anyio` sí.
  - `frontend/src/modules/products/components/ProductDetailPage.tsx` l. 342: texto del admin "JPEG, PNG o WebP · hasta 5 MB · mínimo 200×200 px".
- PR #119 (sin mergear): `api/v1/body_size.py` corta todo request de más de 6 MiB con 413 (`MAX_REQUEST_BYTES`), pensado para uploads de 5 MiB.

## Specs

- S1. Dependencia nueva: Pillow en `backend/pyproject.toml`, fijada por `uv.lock`. La cubre el escaneo de dependencias de CI (#113, US-SEC-11).
- S2. `normalize_image(data: bytes) -> NormalizedImage` en `backend/src/domain/image_normalize.py`, función pura (bytes → bytes, ancho, alto, `content_type="image/webp"`), sin imports de DB ni de storage:
  1. corre la validación actual (magic bytes, tamaño, mínimo 200×200);
  2. con las dimensiones del header y antes de decodificar, rechaza más de 40 MP (`image_too_large_dimensions`); además fija `Image.MAX_IMAGE_PIXELS`;
  3. `ImageOps.exif_transpose`, conversión a RGB/sRGB (CMYK incluido), mantiene la transparencia;
  4. si el lado mayor pasa 2048 px, lo lleva a 2048 manteniendo la proporción (DI3);
  5. guarda WebP calidad 85 sin EXIF ni XMP; WebP animado → `image_animated` (422).
- S3. Constantes con nombre, sin números mágicos: `MAX_IMAGE_BYTES` según DI4 (recomendado 15 MB), `MAX_IMAGE_PIXELS = 40_000_000`, `MAX_IMAGE_SIDE = 2048`, `WEBP_QUALITY = 85`.
- S4. Endpoint: el upload llama a `normalize_image` en `anyio.to_thread` (decodificar es CPU), la clave de US-IMG-01 se calcula sobre los bytes normalizados y siempre termina en `.webp`, `content_type` `image/webp`. Errores nuevos con el mismo formato 422 que los actuales (`code`, `detail` en español).
- S5. El tope de body de #119 deja pasar el tamaño de DI4 solo en `POST /products/{id}/image` (16 MiB con el sobre del multipart, DI7 confirmada); el resto de la API sigue en 6 MiB.
- S6. Fuera de alcance: fotos ya cargadas (US-IMG-05), placeholder borroso (US-IMG-06), guardar el original (DI3 recomienda no hacerlo).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (deps) | Pillow como dependencia (S1) | `backend/pyproject.toml`, `backend/uv.lock` | — | `uv sync --frozen` instala Pillow; el escaneo de dependencias de CI no reporta vulnerabilidades altas | done |
| T2 | backend (domain) | `normalize_image` (S2, S3) | `backend/src/domain/image_normalize.py` (nuevo), `backend/tests/unit/domain/test_image_normalize.py` (nuevo) | T1, DI3 | Unit: 3000×2000 → 2048×1365; 1200×800 queda igual; EXIF orientación 6 → sale girada y sin EXIF; JPEG con GPS → salida sin EXIF ni XMP; PNG con alfa conserva alfa; JPEG CMYK → RGB; WebP animado → `image_animated`; header de más de 40 MP → `image_too_large_dimensions` sin decodificar (se verifica que no se llama a la decodificación); salida empieza con `RIFF....WEBP`; misma entrada → mismos bytes (hash estable). Cobertura del módulo > 90 % | done |
| T3 | backend (api) | Topes de tamaño y de píxeles (S3, S5) | `backend/src/api/v1/products/image_service.py`, `backend/src/api/v1/body_size.py` (de #119), sus tests | T2, DI4, #119 | Unit/integración: archivo de 14 MB pasa al endpoint de imagen y uno de más de 15 MB → 413 o 422 con motivo (según DI4); otro endpoint con 7 MiB sigue en 413 | done |
| T4 | backend (api) | Upload con normalización (S4) | `backend/src/api/v1/products/router.py`, `backend/tests/integration/api/test_product_image_api.py` | T2, T3, US-IMG-01 | Integración: subir PNG 3000×2000 → 201, `image_url` termina en `.webp`, el archivo guardado mide 2048×1365 y es WebP; JPEG con GPS → archivo guardado sin EXIF; misma foto subida dos veces → misma clave; los 422 actuales siguen; la normalización no bloquea el event loop (corre en `anyio.to_thread`) | done |
| T5 | frontend | Texto del admin con el tope nuevo | `frontend/src/modules/products/components/ProductDetailPage.tsx`, su test | DI4 | Solo si DI4 cambia el tope: el texto dice "JPEG, PNG o WebP · hasta 15 MB · mínimo 200×200 px" y un test lo verifica. Con DI4 = 5 MB esta tarea no aplica | done |
| T6 | docs | Specs al día | `docs/specs/p12_product_media.md` (RF-P12-01, RF-P12-06, criterios), `docs/specs/security.md` §16 | T2 a T4 | Describen el re-encode a WebP, la quita de metadatos, el tope de píxeles y el tamaño máximo elegido | done |
| T7 | gate | Puerta final del PR | — | T1 a T6 | `uv run pytest -q` y e2e de la API verdes; si hubo T5, eslint, tsc y `npm test` verdes | done |

## DoD

- [ ] TDD por tarea.
- [ ] `normalize_image` con más de 90 % de cobertura (regla de dominio de AGENTS.md).
- [ ] Ningún archivo guardado conserva EXIF; verificado por test.
- [ ] Decodificación fuera del event loop.
- [ ] Specs actualizadas (T6).
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- US-IMG-01 mergeada (claves versionadas y storage). Puede ir en paralelo con US-IMG-03.
- #119 mergeado si DI4 sube el tope (el cambio de T3 va sobre `body_size.py`).
- Choques: `products/router.py` y `image_service.py` con los mismos PRs que US-IMG-01; `ProductDetailPage.tsx` con #126 y #131 (solo si hay T5).
- Si producción tiene Caddy adelante (D1), su `request_body` tiene que aceptar el mismo tope; eso va en el PR de deploy, no acá.

## Preguntas abiertas

- DI3 (a confirmar por Gaspar): resolución guardada. Recomendación del diseño: 2048 px, WebP 85, sin guardar el original.
- DI4 (a confirmar por Gaspar): tope de upload. Recomendación del diseño: 15 MB con tope de 40 MP, porque igual se re-encodea.
- DI7 (cerrada 2026-12-13, Gaspar: "dale"): #119 corta todo body de más de 6 MiB, así que el upload de 15 MB lleva una excepción solo para `POST /products/{id}/image` (16 MiB con el sobre del multipart); el resto de la API sigue en 6 MiB.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 7 tareas; DI3, DI4 y DI7 con recomendación aplicada. DI7 es nueva: sale del cruce con #119.
- L2 (2026-12-13): Gaspar confirmó DI7 (excepción de tamaño solo para el upload de imagen). T3 ya no espera esa respuesta; sigue esperando el merge de #119.
- L3 (2026-12-13): Backend Developer. Gaspar aprobó sumar Pillow. T1 a T4 y T6 hechas en `feat/us-img-02-normalizar` (PR #143, junto con T5 de frontend-developer). DI3 y DI4 con la recomendación del diseño, a confirmar por Gaspar. La validación pasó a `domain/image_validation.py` y se borró `api/v1/products/image_service.py`. Bug encontrado y arreglado: el lector de header de WebP con pérdida (chunk `VP8 `) buscaba el código de inicio 3 bytes antes, así que todo WebP con pérdida normal se rechazaba como `image_too_small`. Suite 2599 passed; e2e 49/49 (I1 ahora espera el WebP). Base: US-IMG-01 (#145).
