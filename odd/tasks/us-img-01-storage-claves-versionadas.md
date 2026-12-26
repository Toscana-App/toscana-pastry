# US-IMG-01 — Storage de imágenes con puerto y claves versionadas

Objetivo: sacar el guardado de fotos de producto del router a un puerto `ImageStorage` con adaptador local, guardar cada foto con una clave versionada (`products/<product_id>/<hash>.<ext>`) y devolver `image_url` absoluta. El upload queda atómico y sin I/O sincrónico. Todavía sin re-encode (eso es US-IMG-02).
Branch: sugerida `feat/us-img-01-storage-claves`. Delivery: ask-on-risk. Runners (desde `backend/`): `uv run pytest -q`; API e2e `python backend/e2e/run.py`.
Capas: backend, docs. Esfuerzo: M. Prioridad: primera del backlog de imágenes; habilita 02, 03, 04 y 05.

## Historia

COMO administradora de Toscana
QUIERO que al cambiar la foto de un producto la tienda muestre la nueva enseguida y que nunca quede un producto apuntando a un archivo borrado
PARA no tener fotos viejas ni rotas en el catálogo.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry" de principal-engineer, https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL (secciones "Backend", "Orden del upload", "DB", "Servido" y "US-IMG-01").
- Spec de pantalla: `docs/specs/p12_product_media.md` (RF-P12-01..06, RNF-P12-01..03). Seguridad: `docs/specs/security.md` §16.
- Código verificado en `main` (c6f2c36, 2026-12-13), bajo `backend/`:
  - `src/api/v1/products/router.py`: `upload_product_image` (l. 552) hace `await file.read()` sin tope, borra el archivo viejo con `unlink` antes de escribir, escribe `<id>.<ext>` con `write_bytes` (sincrónico) y después `repo.update`. `delete_product_image` (l. 586) borra el archivo antes de limpiar la fila. `_list_item` (l. 259) y `_detail_response` (l. 273) serializan `image_url`.
  - `src/api/v1/products/image_service.py`: magic bytes JPEG/PNG/WebP, `MAX_IMAGE_BYTES` 5 MB, mínimo 200×200 por header.
  - `src/api/v1/products/dependencies.py`: `get_media_root()` desde `settings.MEDIA_ROOT`.
  - `src/main.py`: `StaticFiles` montado en `/media`, sin `Cache-Control`.
  - `src/core/config.py`: `MEDIA_ROOT`, `PUBLIC_BASE_URL`, `validate_for_startup` (falla en prod por secretos de dev).
  - `src/domain/models.py` `Product.image_url` (l. 221) y `src/data/models.py` `ProductORM.image_url` (l. 173); migración `0009_products_available_image.sql`.
  - `tests/integration/api/test_product_image_api.py`: suite del upload.
- PR #119 (US-SEC-06, sin mergear) agrega `api/v1/uploads.py` `read_upload_capped` (es el "G6" del diseño) y el middleware `api/v1/body_size.py` con tope global de 6 MiB.

## Specs

- S1. Puerto en `src/domain/image_storage.py`, sin imports de DB ni de clientes cloud: `ImageStorage` con `async put(key: str, data: bytes, content_type: str) -> None`, `async delete(key: str) -> None` y `public_url(key: str) -> str`. En el mismo módulo, `product_image_key(product_id, data, ext) -> str` devuelve `products/<product_id>/<sha256(data)[:16]>.<ext>`.
- S2. `LocalImageStorage` en `src/data/storage/local_image_storage.py`: escribe en `MEDIA_ROOT/<key>` con `anyio.to_thread`, escritura atómica (archivo temporal en el mismo directorio + `os.replace`), crea los directorios que falten y rechaza claves que salgan de la raíz (`..`, absolutas, separadores de Windows). `delete` es idempotente. `public_url` = `MEDIA_PUBLIC_BASE_URL` + `/` + clave.
- S3. `InMemoryImageStorage` solo para tests, con la misma interfaz.
- S4. Config: `IMAGE_STORAGE` (por defecto `local`; en esta US solo se acepta `local`) y `MEDIA_PUBLIC_BASE_URL` (por defecto en dev `http://localhost:8000/media`). `validate_for_startup` falla con un valor de `IMAGE_STORAGE` desconocido y, en prod, según DI9.
- S5. `get_image_storage()` en `src/api/v1/products/dependencies.py` elige el adaptador por `IMAGE_STORAGE`; el router deja de usar `get_media_root` para fotos de producto.
- S6. Migración `backend/migrations/NNNN_products_image_key.sql` (próximo número libre en `main` al implementar; hoy 0027 a 0029 están tomados por #118/#126/#127/#136/#139/#140 y 0030 está reservado por US-SAB-05, así que 0031 o mayor): renombra `products.image_url` a `products.image_key` y quita el prefijo `/media/` de las filas existentes (`/media/products/<id>.png` → `products/<id>.png`). ORM y dominio pasan a `image_key`.
- S7. Lectura: la API sigue devolviendo el campo `image_url` (mismo nombre, el front no cambia de contrato), ahora absoluto, armado con `storage.public_url(image_key)`; `null` sin imagen. Aplica a todo lo que hoy serializa `image_url` (RF-P12-04: listado, detalle, catálogo y detalle de tienda).
- S8. Orden del upload: (1) leer con tope (`read_upload_capped` de #119); (2) validar como hoy; (3) clave nueva con S1 (la extensión sale del tipo real); (4) `storage.put(nueva)`; (5) actualizar la fila y commitear; (6) si 5 falla, `storage.delete(nueva)` y error; (7) recién después del commit, `storage.delete(vieja)`; si falla, se loguea y la respuesta sigue siendo 201.
- S9. Borrado (`DELETE /products/{id}/image`): primero se limpia la fila y se commitea, después se borra el archivo; si falla el borrado del archivo se loguea y responde 204.
- S10. Servido de `/media`: respuestas con `Cache-Control: public, max-age=31536000, immutable` y `X-Content-Type-Options: nosniff`; sin listado de directorio. Una clave nunca se sobrescribe, así que no hace falta invalidar caché.
- S11. Fuera de alcance: re-encode (US-IMG-02), front (US-IMG-03), bucket (US-IMG-04), migrar archivos existentes (US-IMG-05), comprobantes de transferencia (son privados y no cambian).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Puerto `ImageStorage` y `product_image_key` (S1) | `src/domain/image_storage.py` (nuevo), `tests/unit/domain/test_image_storage.py` (nuevo) | — | Unit: mismos bytes → misma clave; otros bytes → otra clave; formato `products/<id>/<16 hex>.<ext>`; `product_id` con `/` o `..` → `ValueError`; el módulo no importa `sqlalchemy`, `data` ni clientes cloud | done |
| T2 | backend (data) | `LocalImageStorage` e `InMemoryImageStorage` (S2, S3) | `src/data/storage/__init__.py`, `src/data/storage/local_image_storage.py` (nuevos), fake en el paquete de tests, `tests/unit/data/test_image_storage_contract.py` (nuevo) | T1 | Suite de contrato parametrizada contra InMemory y Local (`tmp_path`): `put` + leer bytes iguales; `delete` dos veces sin error; clave con `..`, absoluta o con `\` → `ValueError` sin tocar disco; `public_url` = base + `/` + clave; si `os.replace` falla no queda archivo parcial; el I/O corre en `anyio.to_thread` | done |
| T3 | backend (config) | `IMAGE_STORAGE` y `MEDIA_PUBLIC_BASE_URL` (S4) | `src/core/config.py`, `tests/unit/test_startup_config.py`, `backend/.env.example` | DI9 | Unit: por defecto `local` y `http://localhost:8000/media`; `IMAGE_STORAGE=foo` → `validate_for_startup` falla nombrando la variable; en prod, la regla que elija DI9; `.env.example` lista los nombres sin valores reales | done |
| T4 | backend (api) | `get_image_storage()` (S5) | `src/api/v1/products/dependencies.py` | T2, T3 | Los tests de la API sobreescriben la dependencia con InMemory; `local` devuelve `LocalImageStorage` sobre `MEDIA_ROOT` | done |
| T5 | backend (db) | Migración `image_url` → `image_key` y renombre en ORM, dominio y repositorio (S6) | `migrations/NNNN_products_image_key.sql` (nuevo), `src/data/models.py`, `src/domain/models.py`, `src/data/repositories/sql_product_repository.py`, `tests/integration/data/test_migration_NNNN.py` (nuevo, patrón de `test_migration_0024.py`) | — | Test de migración: fila con `/media/products/x.png` → `image_key = products/x.png`; fila `NULL` sigue `NULL`; la columna `image_url` ya no existe. Número tomado de `main` el día de implementar (≥ 0031) | done |
| T6 | backend (api) | `image_url` absoluta en las lecturas (S7) | `src/api/v1/products/router.py` (`_list_item`, `_detail_response` y cualquier otro serializador de `image_url`), `tests/integration/api/test_products_api.py`, `test_products_listing.py` | T4, T5 | Integración: listado, detalle, catálogo y detalle de tienda devuelven `image_url` = `MEDIA_PUBLIC_BASE_URL/products/...` absoluta, y `null` sin imagen, para `admin`, `negocio` y `cliente`; el schema sigue llamando al campo `image_url` | done |
| T7 | backend (api) | Upload y borrado atómicos con claves versionadas (S8, S9) | `src/api/v1/products/router.py`, `tests/integration/api/test_product_image_api.py` | T4, T5, #119, #121 | Integración: 201 con URL absoluta y clave `products/<id>/<hash>.<ext>`; reemplazo → URL distinta y el archivo viejo se borra solo después del commit; falla simulada de la DB → la clave nueva se borra, la vieja sigue y la fila no cambia; falla al borrar la vieja → 201 y log; DELETE → 204, fila en `NULL` y archivo borrado; 403 con `cliente` y `negocio`; los 422 actuales (tipo, tamaño, dimensiones) sin cambios; no queda `write_bytes` ni `unlink` sincrónico en el router | done |
| T8 | backend (api) | Headers de `/media` (S10) | `src/main.py` (o un `StaticFiles` propio en `src/api/v1/products/`), `tests/integration/api/test_media_static.py` (nuevo) | T2 | Integración: `GET /media/products/<id>/<hash>.png` → 200 con `Cache-Control: public, max-age=31536000, immutable` y `X-Content-Type-Options: nosniff`; `GET /media/products/` → 404 | done |
| T9 | docs | Specs al día | `docs/specs/p12_product_media.md` (RF-P12-01, 03, 04; RNF-P12-02, 03), `docs/specs/api_endpoints.md` (`image_url` absoluta), `docs/specs/security.md` §16 (nombre de archivo = clave versionada) | T5 a T8 | Las tres specs describen la clave versionada, la URL absoluta, el orden atómico y el borrado post-commit; nada más cambia | done |
| T10 | backend (gate) | Puerta final del PR | — | T1 a T9 | `uv run pytest -q` y `python backend/e2e/run.py` verdes; ningún test existente modificado para hacerlo pasar salvo los que esperaban `/media/...` relativo; el front sigue mostrando fotos con la URL absoluta (verificado a mano en `npm run dev`) | done (front verificado por código, no en navegador) |

## DoD

- [ ] TDD por tarea: cada cambio entra con su test antes del código.
- [ ] `uv run pytest -q` y el e2e de la API verdes.
- [ ] `domain/image_storage.py` sin imports de DB ni cloud (T1).
- [ ] Sin I/O de archivos sincrónico en endpoints async (AGENTS.md, Async-first).
- [ ] Migración con su test y número libre en `main`.
- [ ] Specs actualizadas (T9).
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **#119 (US-SEC-06):** trae `read_upload_capped` y el tope de body. Recomendado: implementar después de su merge (DI8). Si no está mergeado, el PR se apila sobre su rama.
- **#121 (US-SEC-05):** cambia `get_db` para hacer rollback en error. El orden de S8 necesita un commit explícito antes de borrar el archivo viejo; usar el mecanismo que deje #121.
- **Choques de archivos:** `products/router.py` (#115, #119, #120, #126, #128, #136, #140), `domain/models.py` y `data/models.py` (#123, #126, #127, #140), `sql_product_repository.py` (#115, #123, #126, #140), `core/config.py` y `main.py` (#110, #118, #121, #123, #126, #136, #139, #140), `test_product_image_api.py` (#116, #117, #119, #136), `.env.example` y `test_startup_config.py` (#118, #136, #139). Ir después de esos merges o rebasear.
- **Migraciones:** 0027 (#118, #136, #139), 0028 y 0029 (stack de sabores y #140), 0030 reservado por US-SAB-05. Tomar el próximo libre en `main`.
- Desbloquea US-IMG-02, US-IMG-03 y US-IMG-04.

## Preguntas abiertas

Cada una ya está aplicada en las tareas con la recomendación. Si Gaspar elige otra cosa, cambia solo esa pieza.

- DI8 (a confirmar por Gaspar): ¿US-IMG-01 espera el merge de #119 o incluye su propio tope de lectura? Recomendación: esperar #119 (o apilarse), para no duplicar `read_upload_capped`.
- DI9 (a confirmar por Gaspar): ¿`MEDIA_PUBLIC_BASE_URL` es obligatoria en prod también con storage local? El diseño solo la exige con `s3`. Recomendación: sí, obligatoria y `https` en prod; si falta, el arranque falla (igual que los secretos de #118). Si no, en prod las URLs saldrían con `localhost`.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura de principal-engineer y `main` @ c6f2c36. 10 tareas en un PR de backend; DI8 y DI9 con recomendación aplicada.
- L2 (2026-12-13): implementado en `feat/us-img-01-storage-claves` (base: `main` + merge de #119 y #121, que trae #110). T1–T9 hechas con TDD. Migración `0031_products_image_key.sql` (0027–0030 tomadas o reservadas en ramas abiertas). DI8 aplicada (apilado sobre #119, sin duplicar `read_upload_capped`); DI9 aplicada (`MEDIA_PUBLIC_BASE_URL` obligatoria y https en prod). Extra: caso e2e I1 (upload → URL absoluta → `/media` con `immutable` y `nosniff` → borrado). `uv run pytest -q` 2561 passed; e2e 49/49. T10: el front usa `image_url` tal cual en `src`, así que la URL absoluta funciona sin cambios; no se probó en navegador. Se ajustaron 4 tests existentes: los de `test_product_image_api.py` que esperaban `/media/...` relativo (reescritos contra el storage en memoria) y 3 fixtures de "config de prod válida" que ahora suman `MEDIA_PUBLIC_BASE_URL`.
