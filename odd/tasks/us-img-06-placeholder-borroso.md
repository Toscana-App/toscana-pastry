# US-IMG-06 — Placeholder borroso mientras carga la foto

Objetivo: que mientras carga una foto de producto se vea una versión borrosa de 16 px en vez de un hueco. Es lo que da la sensación de "carga async" que pidió Gaspar. DI5 confirmada por Gaspar (2026-12-13): entra en el backlog.
Branch: sugerida `feat/us-img-06-placeholder-borroso`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend); `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build` (frontend).
Capas: backend, frontend, docs (un PR con las dos capas). Esfuerzo: S/M.

## Historia

COMO cliente que abre la tienda con una conexión lenta
QUIERO ver enseguida una idea de cada foto mientras termina de cargar
PARA no sentir que la página está vacía o rota.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (tabla de evaluación: `placeholder="blur"` + `blurDataURL`; "US-IMG-06").
- `normalize_image` (US-IMG-02), `ProductImage` (US-IMG-03), serializadores `_list_item` y `_detail_response` de `backend/src/api/v1/products/router.py`.

## Specs

- S1. Dominio: `make_blur_placeholder(image) -> str` en `backend/src/domain/image_normalize.py`: WebP de 16 px en el lado mayor, como `data:image/webp;base64,...`, de menos de 1 KB.
- S2. DB: columna `products.image_placeholder TEXT NULL` (migración con el próximo número libre en `main`). ORM y dominio la suman.
- S3. Upload: genera y guarda el placeholder junto con la clave, en la misma transacción. Borrado de imagen: lo deja en `NULL`. Reemplazo: lo reemplaza.
- S4. Lectura: las respuestas que tienen `image_url` suman `image_placeholder` (string o `null`). El cliente nunca lo puede mandar (`extra="forbid"` ya lo cubre).
- S5. Front: `image_placeholder` en los tipos; `ProductImage` usa `placeholder="blur"` y `blurDataURL` cuando hay placeholder, y nada cuando no hay.
- S6. Fotos que ya estaban cargadas: según DI13.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | `make_blur_placeholder` (S1) | `backend/src/domain/image_normalize.py`, `backend/tests/unit/domain/test_image_normalize.py` | US-IMG-02 | Unit: devuelve `data:image/webp;base64,`; decodificado mide 16 px en el lado mayor y respeta la proporción; pesa menos de 1 KB para una foto de 2048 px; misma entrada → mismo string | done |
| T2 | backend (db) | Columna `image_placeholder` (S2) | `backend/migrations/NNNN_products_image_placeholder.sql` (nuevo), `backend/src/data/models.py`, `backend/src/domain/models.py`, `backend/src/data/repositories/sql_product_repository.py`, `backend/tests/integration/data/test_migration_NNNN.py` (nuevo) | — | Test de migración: la columna existe, admite `NULL` y las filas existentes quedan en `NULL`. Número libre en `main` al implementar | done |
| T3 | backend (api) | Guardar y devolver el placeholder (S3, S4) | `backend/src/api/v1/products/router.py`, `backend/src/api/v1/products/schemas.py`, `backend/tests/integration/api/test_product_image_api.py`, `test_products_api.py` | T1, T2 | Integración: upload → listado, detalle, catálogo y detalle de tienda devuelven `image_placeholder` no vacío; DELETE → `null`; reemplazo → otro valor; producto sin foto → `null`; `PATCH` con `image_placeholder` → 422 | done |
| T4 | frontend | Tipos y `ProductImage` con blur (S5) | `frontend/src/modules/products/types.ts` (y los tipos del catálogo y la tienda que tengan `image_url`), `frontend/src/components/media/ProductImage.tsx`, `ProductImage.test.tsx`, las 3 pantallas de US-IMG-03 | T3, US-IMG-03 | Unit: con placeholder, `next/image` recibe `placeholder="blur"` y ese `blurDataURL`; sin placeholder, sin blur; las 3 pantallas pasan el valor | done |
| T5 | backend (script) | Placeholders de fotos existentes (S6) | `backend/scripts/migrate_product_images.py` y su test | US-IMG-05, DI13 | Según DI13: el script completa `image_placeholder` de las filas con foto y sin placeholder; idempotente; `--dry-run` no escribe | done (en US-IMG-05, PR #148) |
| T6 | docs | Specs al día | `docs/specs/api_endpoints.md`, `docs/specs/p12_product_media.md` | T3 | El campo `image_placeholder` está documentado (tipo, cuándo es `null`) | done |
| T7 | gate | Puerta final del PR | — | T1 a T6 | Backend y frontend verdes (pytest, eslint, tsc, `npm test`, build); Lighthouse de CI sin bajar | pending (CI) |

## DoD

- [ ] TDD por tarea, backend y frontend.
- [ ] Placeholder de menos de 1 KB verificado por test.
- [ ] Migración con su test y número libre en `main`.
- [ ] Un PR con CI verde (las dos capas). El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- US-IMG-02 y US-IMG-03 mergeadas; US-IMG-05 para T5.
- Choques: los mismos de US-IMG-01 (router, modelos, repositorio) y de US-IMG-03 (pantallas, tipos).

## Preguntas abiertas

- DI5 (cerrada 2026-12-13, Gaspar: "si"): placeholder borroso, sí.
- DI13 (cerrada 2026-12-13, Gaspar: "Dejalas así"): sí, el script de US-IMG-05 lo completa. Pregunta original: ¿las fotos ya cargadas también tienen placeholder? El diseño no lo dice. Recomendación: sí, que el script de US-IMG-05 lo complete (T5); si no, esas fotos se ven sin blur hasta que se vuelvan a subir.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 7 tareas en un PR de backend y frontend; DI5 y DI13 con recomendación aplicada.
- L2 (2026-12-13): Gaspar confirmó DI5. La US ya no está condicionada: arranca cuando US-IMG-02 y US-IMG-03 estén mergeadas.
- L3 (2026-12-13): Backend Developer. T1 a T3 y T6 hechas en `feat/us-img-06-placeholder-borroso` (la rama que abrió frontend-developer con T4, PR #146). Migración `0032_products_image_placeholder.sql`. La subida también devuelve `image_placeholder`. Editar un producto conserva el placeholder (test). T5 no se hace: depende de US-IMG-05 (DI1, ahora Garage) y DI13. Suite 2613 passed; e2e 49/49. Base: US-IMG-02 (#143) y US-IMG-03 (#144).
- L4 (2026-12-14, backend-developer): T5 hecha en el script de US-IMG-05 (#148): las filas con foto y sin placeholder lo reciben (idempotente, `--dry-run` no escribe). DI13 confirmada por Gaspar ("Dejalas así").
