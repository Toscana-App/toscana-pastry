# US-IMG-05 — Migrar las fotos ya cargadas

Objetivo: pasar las fotos de producto que ya están en `backend/media/products/<id>.<ext>` al formato nuevo (normalizadas a WebP con clave versionada) y al storage elegido, con un script idempotente que primero se puede correr en modo prueba. Los originales no se borran hasta que Gaspar lo confirme.
Branch: sugerida `feat/us-img-05-migrar-imagenes`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (desde `backend/`).
Capas: backend (script), docs. Esfuerzo: S/M.

## Historia

COMO dueño de Toscana
QUIERO que las fotos que ya cargué también queden livianas y en el storage nuevo
PARA no tener que volver a subirlas una por una.

## Fuente de verdad

- **Diseño (manda sobre este ODD):** Doc "Arquitectura de imágenes toscana-pastry", https://claude.ai/artifact/5wT8DtL57dfi5MHm3mgRuL ("Riesgos y bordes": fotos ya cargadas; "Tests": script contra una DB de prueba con 2 productos; "US-IMG-05").
- `normalize_image` de US-IMG-02, `ImageStorage` y `image_key` de US-IMG-01 (después de su migración, las filas viejas quedan como `products/<id>.<ext>`, sin hash).
- En `main` (c6f2c36) no existe `backend/scripts/`. Los tests de integración usan Postgres (`TEST_DATABASE_URL`, base terminada en `_test`).

## Specs

- S1. `backend/scripts/migrate_product_images.py`, async, reutiliza el engine y los repositorios de la app. Para cada producto con `image_key` que no tenga la forma versionada `products/<id>/<hash>.webp`: lee el archivo original desde `MEDIA_ROOT`, lo normaliza, lo sube al storage configurado con la clave nueva, actualiza `image_key` y commitea por producto.
- S2. `--dry-run`: no escribe en el storage ni en la DB; informa qué haría.
- S3. Idempotente: una segunda corrida no cambia nada (0 migrados).
- S4. Si falta el archivo o la normalización falla, ese producto se informa y su fila no cambia; el script sigue con el resto y termina con código de salida distinto de 0 si hubo errores.
- S5. Reporte final: migrados, ya al día, sin archivo, con error (por id de producto).
- S6. Los originales quedan en su lugar. Borrarlos es un paso aparte que solo corre cuando Gaspar confirma (DI12).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (script) | Script de migración (S1 a S5) | `backend/scripts/migrate_product_images.py` (nuevo) | US-IMG-01, US-IMG-02, US-IMG-04 | Ver T2 | done |
| T2 | backend (test) | Tests del script contra una DB de prueba | `backend/tests/integration/test_migrate_product_images.py` (nuevo) | T1 | Con 2 productos (uno con PNG viejo en `MEDIA_ROOT` de `tmp_path`, otro sin archivo): `--dry-run` no cambia filas ni storage y lista los dos; corrida real → el primero queda con `products/<id>/<hash>.webp` y el archivo existe en el storage, el segundo queda igual y figura en "sin archivo", salida ≠ 0; segunda corrida → 0 migrados; el PNG original sigue en disco | done |
| T3 | docs | Runbook | `docs/specs/p12_product_media.md` (sección "Migración de fotos existentes") | T1 | Explica: backup antes (US-SEC-21), correr primero con `--dry-run`, variables necesarias, cómo leer el reporte y que los originales no se tocan | done |
| T4 | ops (Gaspar) | Correr el script en producción | — | T1 a T3, merge, US-IMG-04 T6 | Lo decide y lo corre Gaspar (o lo autoriza): primero `--dry-run`, después la corrida real; reporte guardado | blocked |
| T5 | backend (script) | Borrar originales verificados | `backend/scripts/migrate_product_images.py` (flag aparte) y su test | T4, DI12 | Solo si Gaspar lo confirma: borra un original únicamente si la fila apunta a una clave versionada que existe en el storage; con `--dry-run` no borra nada | blocked |
| T6 | gate | Puerta final del PR | — | T1 a T3 | `uv run pytest -q` verde | in progress |

## DoD

- [x] TDD: T2 escrito antes que el script.
- [x] Idempotencia y `--dry-run` verificados por test.
- [x] Ningún original borrado por el script de este PR.
- [x] Runbook en la spec (T3).
- [ ] Un PR con CI verde. El merge y la corrida en producción los decide Gaspar.
- [ ] Log actualizado.

## Dependencias

- US-IMG-02 mergeada (normalización) y US-IMG-04 mergeada (DI1 = Garage: el script sube a Garage).
- US-SEC-21 (backups, #133): conviene tener backup antes de T4.
- Sin choques de archivos con PRs abiertos (carpeta `backend/scripts/` nueva).

## Preguntas abiertas

- DI12 (cerrada 2026-12-13, Gaspar: "Dejalas así"): los originales quedan en su lugar; T5 solo si Gaspar lo pide. Pregunta original: ¿cuándo se borran los originales? El diseño dice "se guardan hasta que Gaspar confirme", sin más detalle. Recomendación: quedan en su lugar después de la migración y se borran con un flag aparte (T5) solo cuando confirmes que la tienda muestra todas las fotos bien.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde el Doc de arquitectura y `main` @ c6f2c36. 6 tareas; T4 y T5 esperan a Gaspar.
- L2 (2026-12-13): DI1 = Garage self-hosted. El script sube a Garage, así que depende de US-IMG-04 mergeada y de que Gaspar haya hecho su T6.
- L3 (2026-12-13, backend-developer): implementado en `feat/us-img-05-migrar-imagenes` (base: US-IMG-06 + US-IMG-04). T2 primero (14 tests contra Postgres de prueba): `--dry-run` sin escrituras, corrida real (clave `.webp` versionada, objeto en el storage, placeholder, original intacto), segunda corrida con 0 migradas, sin archivo y con error informados con salida 1, clave insegura en la DB, producto borrado (soft delete) también migrado, carrera con una subida del admin (gana la del admin y se borra el objeto huérfano, salvo que sea la misma clave), falla del storage, `LocalImageStorage` y la CLI. El update es condicional a la clave vieja. Además de lo que pide S1, guarda el placeholder borroso de US-IMG-06 en cada foto migrada. Probado también a mano contra el Garage del contenedor de la T8 de US-IMG-04: migrada, ya al día en la segunda corrida y servida por el endpoint web.
- L4 (2026-12-14, backend-developer): ajustes de la revisión de code-reviewer en #148 (Gaspar: "Sí, pasalas"). DI12 y DI13 confirmadas por Gaspar ("Dejalas así"). El script ahora también procesa filas con clave `.webp` y sin placeholder: si el archivo ya está normalizado mantiene la clave y solo guarda el placeholder (UPDATE solo si sigue en `NULL`; nueva línea "Placeholder agregado" en el reporte); si es un WebP de US-IMG-01 sin normalizar, lo normaliza a una clave nueva. Los errores del storage incluyen `ImageStorageUnavailable` (#147). Runbook: objeto huérfano si falla el UPDATE (re-correr lo reutiliza) y copiar del bucket a `--source` si una foto vive solo en Garage. 6 tests nuevos.
