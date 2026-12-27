# US-UNI-02 — Una sola definición de unidades

Objetivo: que las 5 unidades (`kg`, `g`, `L`, `ml`, `unidad`), su familia (peso, volumen, unidad) y su factor de conversión estén definidas en un solo lugar del backend, y que el resto del backend y el frontend las tomen de ahí. Sin cambio de comportamiento: mismas unidades, mismos precios.
Branch: sugerida `refactor/us-uni-02-unidades`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + api) + frontend + docs. Esfuerzo: M. Prioridad: **primera** del backlog de unidades; la usa US-UNI-01.

## Historia

COMO administradora de Toscana
QUIERO que insumos, recetas, importación y calculadora acepten exactamente las mismas unidades y las conviertan igual
PARA no tener un insumo que se acepta en una pantalla y falla en otra.

## Fuente de verdad

- Propuesta de improver-product pasada por Gaspar el 2026-12-24 ("envíaselo a scrum-master para que defina las tareas y luego que se lo pase al desarrollador"), punto 2.
- Código verificado en `main` (2704169, 2026-12-24). Las unidades hoy están en 7 lugares:
  - `backend/src/domain/models.py:24` `STOCK_UNITS = ("kg", "g", "L", "ml", "unidad")`; lo usan `Ingredient` (l. 172) y `RecipeItem` (l. 208).
  - `backend/src/domain/pricing.py:5-19` `_BASE_FACTORS` y `_UNIT_FAMILY` con `"l"` en minúscula; `_fold_unit` (l. 22) hace `casefold`, así que `"L"` también funciona.
  - `backend/src/domain/ingredients_import.py:7-11` regex con `(kg|g|L|ml|unidad)` escrito a mano y `_UNIT_CANONICAL` desde `STOCK_UNITS`.
  - `backend/src/api/v1/ingredients/schemas.py:9` `UNITS = Literal[...]`.
  - `backend/src/api/v1/products/schemas.py:14` `RecipeUnit = Literal[...]`.
  - `backend/src/api/v1/imports/adapters/ingredients_adapter.py:20` `_UNIT_CANONICAL` desde `STOCK_UNITS`.
  - `frontend/src/modules/ingredients/types.ts:2` `INGREDIENT_UNITS` y `frontend/src/modules/products/types.ts:5` `RECIPE_UNITS` (los usan `schema.ts`, `IngredientFormPage.tsx`, `ProductFormPage.tsx`, `RecipeEditor.tsx`).
- `backend/src/api/v1/pricing/schemas.py` recibe la unidad como texto y la valida el dominio (`pricing.unit_family`): no cambia.

## Specs

- S1. `backend/src/domain/units.py` (nuevo, dominio puro): enum `Unit` con los 5 valores tal como se guardan hoy (`"L"` en mayúscula), y para cada uno su familia y su factor a la unidad base de la familia (g, ml, unidad). Una función para leer una unidad sin distinguir mayúsculas (`"l"`, `"KG"`) que devuelve el `Unit` canónico o falla con `UnitConversionError` (la clase sigue existiendo y se puede importar desde `domain.pricing`).
- S2. `pricing.py` deja `_BASE_FACTORS` y `_UNIT_FAMILY` y usa `units.py`. `to_base_units`, `unit_family` y `cost_of_quantity` dan exactamente los mismos resultados y los mismos errores que hoy.
- S3. `STOCK_UNITS` en `domain/models.py` pasa a derivarse de `Unit` (mismo orden y valores). La regex de `ingredients_import.py` y los `_UNIT_CANONICAL` se arman desde `Unit`.
- S4. `UNITS` (ingredientes) y `RecipeUnit` (productos) se construyen desde `Unit`. El OpenAPI muestra el mismo enum que hoy.
- S5. Frontend: las listas de unidades salen de un módulo único que no se escribe a mano. Según PU1 (recomendación aplicada): un script del backend genera `frontend/src/lib/units.generated.ts` con valores, familia y factor, y un test del backend falla si el archivo no coincide con `Unit`. `INGREDIENT_UNITS` y `RECIPE_UNITS` se re-exportan desde ahí, así que ningún componente cambia de import.
- S6. Fuera de alcance: la calculadora (US-UNI-01), el redondeo (US-UNI-03), la base de datos (US-UNI-04), agregar o quitar unidades.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Enum `Unit` con familia, factor y lectura sin mayúsculas (S1) | `backend/src/domain/units.py` (nuevo), `backend/tests/unit/domain/test_units.py` (nuevo) | — | Unit: los 5 valores en el orden de `STOCK_UNITS`; familia y factor de cada uno (`kg` 1000 g, `L` 1000 ml); `"l"`, `"Kg"`, `"UNIDAD"` → canónico; `"litro"`, `""`, `None` → `UnitConversionError`; el módulo no importa `sqlalchemy` ni `data`; cobertura > 90 % | pending |
| T2 | backend (domain) | `pricing.py`, `models.py` e `ingredients_import.py` usan `Unit` (S2, S3) | `backend/src/domain/pricing.py`, `backend/src/domain/models.py`, `backend/src/domain/ingredients_import.py` | T1 | `test_pricing.py`, `test_products.py`, `test_ingredients_import.py` y `test_stock.py` verdes **sin tocarlos**; ya no quedan listas de unidades escritas a mano en esos 3 archivos | pending |
| T3 | backend (api) | Schemas e importador desde `Unit` (S3, S4) | `backend/src/api/v1/ingredients/schemas.py`, `backend/src/api/v1/products/schemas.py`, `backend/src/api/v1/imports/adapters/ingredients_adapter.py` | T1 | Integración existente de ingredientes, productos e importación verde sin cambios; un test compara el enum de `unit` del OpenAPI de `POST /ingredients` y de las recetas con `[u.value for u in Unit]`; unidad inválida sigue dando 422 con el mismo mensaje | pending |
| T4 | backend (tooling) | Generador de `units.generated.ts` y test de sincronía (S5, PU1) | `backend/scripts/generate_units_ts.py` (nuevo), `frontend/src/lib/units.generated.ts` (generado, se commitea), `backend/tests/unit/test_units_ts_in_sync.py` (nuevo) | T1 | Correr el script dos veces deja el archivo igual; cambiar un valor en `Unit` sin regenerar → el test falla nombrando el archivo; el archivo lleva un comentario "generado, no editar" y el comando para regenerarlo | pending |
| T5 | frontend | `INGREDIENT_UNITS` y `RECIPE_UNITS` desde el módulo generado (S5) | `frontend/src/modules/ingredients/types.ts`, `frontend/src/modules/products/types.ts`, `frontend/src/lib/units.test.ts` (nuevo) | T4 | Vitest: las dos constantes son iguales a la lista generada; los tests existentes de `ingredients` y `products` verdes sin tocarlos; `tsc --noEmit` verde (los tipos `IngredientUnit` y `RecipeUnit` siguen existiendo) | pending |
| T6 | docs | Specs al día | `docs/specs/p02_ingredients.md` (unidades); `docs/specs/api_endpoints.md` si nombra las unidades | T2 a T5 | Las specs dicen dónde vive la lista de unidades y cómo regenerar el archivo del frontend; nada más cambia | pending |
| T7 | gate | Puerta final del PR | — | T1 a T6 | Backend y frontend verdes como en Runners; ningún test existente modificado; CI verde | pending |

## DoD

- [ ] TDD por tarea; `domain/units.py` con cobertura > 90 %.
- [ ] Cero cambios de comportamiento: los tests existentes pasan sin tocarlos.
- [ ] Una sola lista de unidades en el backend (`domain/units.py`) y una sola generada en el frontend.
- [ ] Ningún archivo listado en `odd/elyx/design/sync.json` cambia (verificado: los componentes de insumos y recetas no están en ese archivo).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Sin bloqueos. No espera decisiones de Gaspar (PU1 es técnica y va con la recomendación).
- Desbloquea US-UNI-01 (la calculadora valida y convierte con `Unit`).
- PRs abiertos: ninguno toca estos archivos hoy (revisado el 2026-12-24 contra los 20 PRs abiertos). #181 (stock) y #178 (redondeo 99) ya están en `main`; #127 a #132 (sabores) se cerraron sin merge y los sabores ya están en `main` (`Variant`, migraciones 0028 y 0029).

## Preguntas abiertas

- PU1 (técnica, recomendación aplicada): ¿el frontend toma las unidades de la API o de un archivo generado? Recomendación: **archivo generado** (`units.generated.ts`) con test de sincronía en el backend. Así los formularios no dependen de un request extra para mostrar el select, y si alguien cambia el enum sin regenerar, el CI falla. La alternativa es un endpoint público `GET /api/v1/units` y un fetch en cada formulario.

## Log

- L1 (2026-12-24): backlog creado por el Scrum Master desde la propuesta de improver-product y `main` @ 2704169. 7 tareas en un PR FE + BE. CodeGraph no está disponible en este entorno: los usos se ubicaron con una búsqueda de texto sobre `backend/src` y `frontend/src`; conviene confirmarlos con CodeGraph al implementar.
