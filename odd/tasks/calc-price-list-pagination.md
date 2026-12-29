# Calc price-list: paginar antes de enriquecer — no cargar todo el catálogo activo

Objetivo: que `GET /calc/products/price-list` paginado enriquezca costos solo de la página devuelta, en vez de cargar y calcular costos de todo el catálogo coincidente. Backend únicamente, sin migración ni cambio de contrato.
Baseline: `origin/main` @ `0944a624` (2026-12-29). PR #234 (escape de `%`/`_` en búsquedas calc, mismo archivo) sigue abierto: la rama se corta tras su merge o se rebasa sobre él.
Branch: `feature/calc-price-list-pagination` sobre `origin/main`. Delivery: 1 PR (T1–T2), draft desde el primer commit.

## Estado actual (evidencia en origin/main)

- `backend/src/data/repositories/calc/sql_calc_product_repository.py:242-255` `list_price_list`: llama `_matched_rows(q, category_id, "active", rounding_mode)` incondicionalmente y corta `rows[start : start + page_size]` en Python cuando `page_size` no es `None`.
- `_matched_rows` (l. 283): `select(CalcProductORM).where(*filters).order_by(func.lower(CalcProductORM.name))` sin `limit`/`offset`, y `_enrich(rows, ...)` sobre todas las filas. `_enrich` (l. 326) y `_lines_for` (l. 349) ya usan consultas de líneas en lote: el batching está bien; el costo extra es proporcional al conjunto coincidente completo, no a la página.
- Patrón a reusar: la rama `sort == "name"` de `list()` (l. 211-229) ya hace `count` + `select ... order_by(lower(name)) .limit(page_size).offset((page-1)*page_size)` y enriquece solo la página.
- Callers: endpoint paginado `GET /calc/products/price-list` (`backend/src/api/v1/calc/router.py:1251-1262`, `page_size` default 50, `le=PAGINATION_MAX=100`) y export CSV `router.py:1295` con `page_size=None`, el único caller que legítimamente quiere todo. El export comparte el camino a propósito.
- La price-list no tiene sort por costo/precio/margen: su única ordenación es `lower(name)`. Por eso paginar antes de enriquecer es seguro aquí. `list()` con `sort=cost|price|margin` (l. 233-239) y `dashboard_data()` necesitan el conjunto completo calculado y quedan como están.
- El cálculo de costos vive en el dominio (`compute_costs` vía `_enrich`): ordenar por costo en SQL rompería la regla de cero lógica de negocio en SQL; esta propuesta no lo intenta.

## Specs

- **S1. Camino paginado.** Cuando `page_size` no es `None`, `list_price_list` aplica el mismo `_filters(q, category_id, "active")` + `order_by(func.lower(CalcProductORM.name))` + `count` + `limit`/`offset`, y enriquece solo las filas de la página con el `_enrich` en lote existente.
- **S2. Export intacto.** Con `page_size=None` se mantiene el camino cargar-todo (`_matched_rows`): la exportación CSV devuelve todos los productos activos, sin cambios.
- **S3. Sin cambios de contrato.** Shape de respuesta, `total`, ordenación, redondeo y guardas (`require_admin`) idénticos. Sin migración, sin cambios de schema, frontend ni API.
- **S4. Fuera de alcance.** Sorts `cost`/`price`/`margin` de `list()`, `dashboard_data()`, columnas de costo desnormalizadas, cambio en la carga completa del export.

## Decisiones

- **D1. ODD nuevo, no absorción en PR #234** (aprobada por Gaspar, 2026-12-29). #234 es un fix de seguridad ya listo; mezclar el refactor de performance arriesga la review. Dependencia suave: cortar/rebasar tras el merge de #234 por el archivo compartido.
- **D2. Extracción de helper.** Si la rama paginada de `list_price_list` duplica el bloque count+select+limit/offset de `list()`, extraer un helper compartido chico en el mismo repositorio; si el diff queda más claro inline, se mantiene inline. Pendiente de criterio del implementador, sin tocar `_matched_rows` ni la rama no-name de `list()`.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: este ODD + brief | `odd/tasks/calc-price-list-pagination.md`, `odd/briefs/calc-price-list-pagination.md` | — | Archivos creados contra baseline `0944a624`; el implementador los incluye en su PR (no están en `origin/main`) | Status: DONE [creado 2026-12-29] |
| T1 | Camino paginado en `list_price_list` | `backend/src/data/repositories/calc/sql_calc_product_repository.py` (solo `list_price_list` y, si aplica, helper compartido) | Merge/rebase sobre #234 | Paginado: consulta con `limit`/`offset` y `_enrich` solo sobre la página; `page_size=None`: `_matched_rows` intacto; misma ordenación `lower(name)` y mismos filtros | Status: OPEN |
| T2 | Tests y gate | `backend/tests/integration/api/test_calc_price_list_api.py` (sumar: request paginada con `total > page_size`, página 2+, aserción de `limit`/`offset` y de que las consultas de líneas cubren solo los ids de la página; export sigue completo) | T1 | Suite `test_calc_price_list_api.py` + calc completa verde; sin cambios de items/total/orden/redondeo vs. baseline | Status: OPEN |

## Status

- Baseline de verificación: `origin/main` @ `0944a624` (2026-12-29).
- Orden de delivery: T0 → T1 → T2, un solo PR `feature/calc-price-list-pagination`, draft desde el primer commit.
- Pendiente explícito: registro en Kanvas (grupo GS, `proposed`). El board está limpio (sin cambios sin commitear), pero la CLI `.agents/skills/kanvas/kanvas.py` sigue ausente en el checkout y `main` está protegida (la edición manual de `kanvas.json` iría por PR docs-only). Registrar apenas la CLI esté disponible o por PR docs-only, con `--as scrum-master`.

## Log

- L1 (2026-12-29): propuesta de product-analyst auditada contra `origin/main` @ `0944a624`. Confirmado: `list_price_list` corta en Python tras enriquecer todo; export es el único `page_size=None`; `list()` `sort=name` ya pagina en SQL.
- L2 (2026-12-29): OK de Gaspar a ODD nuevo (no absorción en PR #234). ODD y brief creados. Kanvas no registrado: board limpio pero CLI ausente y `main` protegida; pendiente explícito.
