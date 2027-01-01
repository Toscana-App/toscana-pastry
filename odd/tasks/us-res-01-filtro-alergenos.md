# US-RES-01 — Filtrar el catálogo por restricciones alimentarias

Objetivo: que cada producto diga qué alérgenos contiene ("Contiene …") y que la tienda permita ocultar los que contienen alguno, con el aviso de trazas y sin afirmar "Sin TACC" ni "Sin gluten". Hoy hay tags libres con filtro de inclusión, sin lista cerrada de alérgenos, sin exclusión, sin URL y sin aviso.
Branch: sugerida `feat/us-res-01-alergenos`, sobre `main` con US-ENT-01, #115, #120 y #198 mergeados. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + db + api + PDF) + frontend (tienda y admin) + docs. Esfuerzo: L. Roles: admin carga; `cliente` y `negocio` ven lo mismo.

## Historia

COMO cliente particular o negocio con alguna restricción alimentaria (celiaquía, intolerancia a la lactosa, alergia a frutos secos)
QUIERO ver en cada producto qué contiene y qué no, y filtrar la tienda por esas etiquetas
PARA elegir rápido lo que puedo comer o revender sin tener que preguntar por WhatsApp.

## Fuente de verdad

- Doc de US del 25/12 (US-1) con revisión de marketing del 26/12. D-M1 decidida por Gaspar: sin "Sin TACC" porque Toscana no tiene la certificación. D-M3 ("Sin lactosa" y "Vegano") sigue abierta y no frena.
- Arquitectura de principal-engineer (26/12), sección US-1. Decisiones de Gaspar aplicadas: 3 ("Contiene frutos secos" en todos los productos actuales; producto sin revisar oculto con filtro activo) y 8 (sacar los tags "Sin TACC"/"Sin gluten" y bloquear que se carguen).
- Diseño de product-designer (26/12), sección 4 (fieldset "Ocultar los que contienen", chips de 44px, conteo con `aria-live`, estados vacíos, "Contiene: …" en la fila y sección "Alérgenos" en el detalle).
- Código verificado en `main` (5abf71b, 2026-12-26):
  - `backend/src/data/models.py`: `ProductORM.tags` (l. 178) JSONB de texto libre; `BudgetItemORM.tags` (l. 353) guarda una copia de los tags en cada ítem de presupuesto.
  - `backend/src/api/v1/products/router.py` (904 líneas): el filtro `tags` es por inclusión y corre en Python (l. 243-248), después de traer todos los productos.
  - `backend/src/api/v1/budgets/router.py` (`budget_whatsapp_link`, l. 627), `backend/src/domain/whatsapp.py` (`budget_whatsapp_message`, l. 39), `backend/src/api/v1/pdf/router.py` y `pdfgenerator/src/pdfgenerator/renderers/`.
  - `frontend/src/components/catalog/ProductsCatalog.tsx`, `frontend/src/components/portal/ProductStoreDetail.tsx`, `frontend/src/modules/shared/tag-chips.tsx`, `frontend/src/modules/products/components/ProductDetailPage.tsx` (admin), `frontend/src/services/storeService.ts`.
  - Elyx: `screens/catalog.elyx` (ProductsCatalog) y `components/badges.elyx` (tag-chips).

## Specs

- S1. Alérgenos como campo propio, aparte de los tags: `products.allergens` (JSONB) con el enum de dominio `Allergen` (`tree_nuts`, `egg`, `milk`, `gluten`, `soy`) y etiquetas "Contiene frutos secos", "Contiene huevo", "Contiene leche", "Contiene gluten", "Contiene soja". Los tags libres siguen como filtro de categoría.
- S2. Revisión: `products.allergens_reviewed` (booleano). La migración carga "Contiene frutos secos" en todos los productos actuales y los deja sin revisar, porque nadie confirmó todavía si llevan huevo, leche, gluten o soja (ver PR1). Guardar la sección de alérgenos en el admin marca el producto como revisado. Un producto nuevo arranca sin revisar.
- S3. Filtro de exclusión. URL de la tienda `?ocultar=frutos-secos,huevo`; API `exclude_allergens=tree_nuts,egg`. La tienda descarta valores desconocidos sin error; la API responde 422 ante un valor desconocido. Con cualquier filtro de alérgenos activo, los productos sin revisar no aparecen (decisión 3). Sin filtro, aparecen todos como hoy.
- S4. El filtro de alérgenos va en la consulta SQL, con el mismo filtro de visibilidad que los conteos (#115). El filtro de tags en Python queda como deuda técnica (fuera de alcance).
- S5. Tags prohibidos (decisión 8): la migración saca de `products.tags` "Sin TACC" y "Sin gluten" (sin distinguir mayúsculas ni acentos ni guiones). Crear o editar un producto con esos tags → 422 `tag_not_allowed`. Los presupuestos ya guardados conservan su copia (S10).
- S6. Aviso de trazas configurable: `storefront_settings.allergen_notice`, con el texto de marketing por defecto ("Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. Puede contener trazas."). Lo edita el admin; se escapa en la web y en el PDF. Se muestra una vez debajo de los filtros y en el detalle del producto.
- S7. Tienda: fieldset "Ocultar los que contienen" con cinco chips de 44px; conteo "{n} productos" con `aria-live`; "Limpiar filtros"; vacío general "No hay productos con esos filtros"; vacío con frutos secos marcado: "Todos nuestros productos llevan harina de almendras, así que contienen frutos secos."; línea "Contiene: frutos secos, huevo" debajo del nombre. El filtro se escribe en la URL con `router.replace`.
- S8. Detalle del producto: sección "Qué contiene" con la lista (frutos secos, huevo, …) y el aviso, antes de agregar al carrito. Producto sin revisar: "Ingredientes sin confirmar. Consultanos por WhatsApp." (texto propuesto, a revisar por marketing). En pantalla no se usa la palabra "alérgenos" (Gaspar, 2027-01-01).
- S9. Admin: en el producto, checkboxes de los cinco alérgenos y botón de guardar que marca revisado; en la lista de productos, badge "Ingredientes sin revisar". La pestaña del producto se llama "Qué contiene" y el campo de configuración "Aviso de trazas". Solo admin (403 para `negocio` y `cliente`).
- S10. PDF del presupuesto y WhatsApp suman la línea "Contiene: …" con los alérgenos actuales del producto al generar el documento (sin copia nueva en el ítem). Ninguno muestra "Sin TACC" ni "Sin gluten" en productos; un presupuesto viejo puede conservar esos tags en su copia.
- S11. Negocio y cliente ven los mismos alérgenos (no dependen del rol). La respuesta del filtro no expone costos ni márgenes.
- S12. Fuera de alcance: "Sin lactosa" y "Vegano" (D-M3), el "Sin gluten" del hero, footer y manifest (#199), mover el filtro de tags a SQL.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | `Allergen`, slugs de URL y tags prohibidos (S1, S3, S5) | `backend/src/domain/allergens.py` (nuevo), `backend/tests/unit/domain/test_allergens.py` (nuevo) | — | Unit: los 5 valores con su etiqueta y su slug (`frutos-secos` ↔ `tree_nuts`); valor desconocido → error; "Sin TACC", "sin tacc", "Sin gluten", "sin-gluten", "SIN GLUTEN" → prohibidos; "Sin azúcar" no | done |
| T2 | backend (db) | Migración de alérgenos, aviso y limpieza de tags (S2, S5, S6) | `backend/migrations/NNNN_product_allergens.sql` (nuevo, provisorio 0039), `backend/src/data/models.py`, `backend/tests/integration/data/test_migration_NNNN.py` (nuevo) | US-ENT-01 (crea `storefront_settings`), PR1 | Test de migración: todo producto existente queda con `["tree_nuts"]` y `allergens_reviewed=false`; "Sin TACC"/"Sin gluten" salen de `tags` y el resto queda; `allergen_notice` con el texto por defecto; ningún otro dato de producto cambia; número tomado de `main` al implementar | done |
| T3 | backend (data) | Filtro por alérgenos en SQL (S3, S4) | `backend/src/data/repositories/sql_product_repository.py`, `backend/src/domain/repositories.py`, test de integración | T2 | Integración: excluir `egg` saca los que lo contienen y los sin revisar; sin filtro aparecen todos; los conteos usan el mismo filtro de visibilidad | done |
| T4 | backend (api) | Tienda y detalle con alérgenos (S3, S6, S8, S11) | `backend/src/api/v1/products/router.py` y schemas, `backend/src/api/v1/storefront/` (US-ENT-01), `test_products_listing.py`, `test_store_variants_api.py` | T3 | Integración: `exclude_allergens=tree_nuts,egg` combina con `q` y `tags`; valor desconocido → 422; respuesta con `allergens` y `allergens_reviewed`, sin costos; `negocio` y `cliente` ven lo mismo; el storefront devuelve `allergen_notice` | done |
| T5 | backend (api) | Admin: carga, revisión, tags prohibidos y aviso (S2, S5, S6, S9) | `backend/src/api/v1/products/router.py` (crear/editar), `backend/src/domain/use_cases/create_product.py`, `update_product.py`, admin del storefront, tests de integración y `test_admin_rbac_matrix.py` | T1, T2 | Integración: guardar alérgenos marca revisado; alérgeno desconocido → 422; tag "Sin TACC" → 422 `tag_not_allowed`; `negocio`/`cliente` → 403; aviso con HTML se guarda como texto y sale escapado | done |
| T6 | backend + pdfgenerator | PDF y WhatsApp con "Contiene: …" (S10) | `backend/src/domain/whatsapp.py`, `backend/src/api/v1/budgets/router.py`, `backend/src/api/v1/pdf/router.py`, `pdfgenerator/src/pdfgenerator/renderers/` (+ tests) | T4 | Unit/integración: mensaje y PDF listan "Contiene: frutos secos, huevo"; aviso escapado en el PDF; ningún "Sin TACC" ni "Sin gluten" de producto | done |
| T7 | frontend (tienda) | Filtro, conteo, vacíos y línea "Contiene" (S7) | `frontend/src/components/catalog/ProductsCatalog.tsx`, `frontend/src/services/storeService.ts`, `frontend/src/modules/shared/tag-chips.tsx` (+ tests) | T4 | Vitest: `/?ocultar=frutos-secos` aplica el filtro al abrir; `?ocultar=xyz` se ignora; marcar un chip escribe la URL con `replace`; conteo anunciado; los dos estados vacíos; "Limpiar filtros"; chips de 44px en `Fieldset.Root`; axe sin violaciones | pending |
| T8 | frontend (tienda) | Sección "Alérgenos" del detalle (S6, S8) | `frontend/src/components/portal/ProductStoreDetail.tsx` (+ test) | T4 | Vitest: lista "Contiene …" y aviso antes de agregar; producto sin revisar muestra el texto de S8; lector de pantalla lee la lista entera | pending |
| T9 | frontend (admin) | Carga de alérgenos y badge (S9), aviso en configuración (S6) | `frontend/src/modules/products/components/ProductDetailPage.tsx`, `ProductsPage.tsx`, `frontend/src/modules/settings/components/SettingsPage.tsx` (+ tests) | T5 | Vitest: checkboxes de los 5; guardar marca revisado; badge en la lista; el 422 de tag prohibido se muestra en el campo; el aviso se edita y guarda | pending |
| T10 | frontend (diseño) | Elyx al día | `odd/elyx/design/screens/catalog.elyx`, `components/badges.elyx`, `screens/admin-products.elyx`, `sync.json` vía `design_sync.py stamp` | T7 a T9 | Los `.elyx` muestran filtro, línea "Contiene", estados vacíos y badge del admin | pending |
| T11 | docs | Specs al día | `docs/specs/api_endpoints.md`, `docs/specs/p03_products_list.md`, `p04_product_detail.md`, `p09_pdf.md`, `p10_whatsapp.md` | T5 | `exclude_allergens`, el 422, `allergens_reviewed`, el bloqueo de tags y el aviso documentados | done |
| T12 | gate | Puerta final del PR | — | T1 a T11 | Runners verdes; CI verde; aviso legal revisado por Gaspar (DoD de la US) | pending |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] Ningún "Sin TACC" ni "Sin gluten" en productos, tienda, detalle, PDF ni WhatsApp.
- [ ] Parámetros validados contra la lista cerrada, con largo máximo; sin SQL armado a mano.
- [ ] RBAC probado (solo admin carga).
- [ ] Migración con su test y número libre en `main`.
- [ ] Elyx actualizado con `design_sync.py stamp`.
- [ ] Specs actualizadas (T11). Textos revisados por marketing; aviso legal revisado por Gaspar.
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Casos de prueba (de la US, ajustados)

1. Admin marca "Contiene huevo" en un producto: aparece en la tienda y en el detalle, y el producto queda revisado.
2. Ocultar "huevo" muestra solo productos revisados sin huevo.
3. Ocultar "huevo" + búsqueda "alfajor" combina ambos.
4. Ocultar "frutos secos" oculta todos y muestra el vacío de harina de almendras.
5. Abrir `/?ocultar=frutos-secos` en otra pestaña aplica el filtro.
6. Valor inexistente en la URL (`?ocultar=xyz`) se ignora sin error.
7. Filtro sin resultados: estado vacío y "Limpiar filtros" funciona.
8. PDF y mensaje de WhatsApp listan "Contiene: …".
9. Lector de pantalla anuncia los alérgenos y el conteo.
10. Negocio y cliente ven los mismos alérgenos.
11. Cargar el tag "Sin gluten" en un producto: la API lo rechaza.

## Dependencias

- **US-ENT-01**: crea `storefront_settings`, donde va `allergen_notice`.
- **#198** (tags sin distinguir mayúsculas, `sql_product_repository.py`), **#115** (conteos, `products/router.py`) y **#120** (PDF, `pdf/router.py` y `products/router.py`): mergear antes o rebasear.
- **#199** saca "sin gluten" del hero, footer y manifest: no choca de archivos, completa la decisión 8 en el portal.
- Migraciones: provisoria 0039.

## Preguntas abiertas

- PR1 — **decidida (Gaspar, 2027-01-01: "Sí, como recomendás")**: va así, los productos de hoy quedan "Contiene frutos secos" y sin revisar, y el filtro los oculta hasta que el admin los revise. Conviene revisarlos antes del deploy. Texto original: todos los productos de hoy quedan con "Contiene frutos secos" y sin revisar. Con eso, al marcar "huevo", "leche", "gluten" o "soja" la tienda queda vacía hasta que el admin revise cada producto. ¿Va así? Recomendación: sí, porque mostrar un producto como "sin huevo" sin que nadie lo haya revisado es un riesgo para quien tiene alergia; conviene revisar los productos antes del deploy. Alternativa: que Gaspar pase la lista de alérgenos de cada producto y la migración los cargue como revisados.
- D-M3 ("Sin lactosa" y "Vegano") sigue abierta y no frena esta US.

## Log

- L1 (2026-12-26): backlog creado por el Scrum Master desde la arquitectura de principal-engineer, el diseño de product-designer y la US del 25/12, contra `main` @ 5abf71b.
- L2 (2027-01-01): frontend T7 a T10 hechos en `feat/us-res-01-filtro-alergenos`, apilada sobre `feat/us-ent-01-envio-o-retiro` (#266) por `storefront_settings`. PR1 aplicada: sin revisar se muestra "Alérgenos sin confirmar" en el detalle y el badge en el admin. El frontend también oculta y rechaza "Sin TACC"/"Sin gluten" como tag. PR borrador; el backend T1 a T6 y T11 se suma a la misma rama.
- L3 (2027-01-01): backend T1 a T6 y T11 en la misma rama (sobre US-ENT-01, #266). Migración **0040** (0039 es de US-MAIL-01, #268): `products.allergens` (JSONB) y `allergens_reviewed`, `storefront_settings.allergen_notice` y la limpieza de "Sin TACC"/"Sin gluten" en `products.tags` (solo Postgres, con test). Filtro `exclude_allergens` en SQL en las dos ramas del listado; el de tags sigue en Python (deuda, S4). `PATCH` con `allergens` marca revisado; `allergens` no se acepta al crear. Tags prohibidos → 422 `tag_not_allowed` solo para lo que se guarda, así un producto viejo sigue editable. PDF y WhatsApp con "Contiene: …" leído al generar; el aviso entra en el PDF y en el hash del `ETag`; pdfgenerator suma `contains` y `allergen_notice` opcionales. `GET /products/tags` no lista los prohibidos. PUT del aviso: omitido conserva el guardado.
- L4 (2027-01-01): pedido de Gaspar, "alérgenos" no se usa en Argentina. Frontend: la sección del detalle pasa a "Qué contiene" (lista con el nombre de cada uno), "Ingredientes sin confirmar. Consultanos por WhatsApp.", badge "Ingredientes sin revisar", pestaña "Qué contiene" con botón "Guardar" y mensajes sin la palabra, y "Aviso de trazas" en configuración. El filtro sigue como "Ocultar los que contienen". Quedan en el backend tres mensajes con la palabra (validación del aviso y valor desconocido o lista larga en `exclude_allergens`).
