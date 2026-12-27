# US-SAB-01 — Sabores en el producto (admin)

Objetivo: que la dueña cargue hasta 10 sabores por producto, cada uno con sus insumos extra sobre la receta base, y vea el costo y el precio de cada sabor en vivo. Deja la tabla de sabores y el dominio que calcula la receta efectiva, que usan todas las demás historias.
Branch: sugerida `feat/us-sab-01-admin-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: DB, backend, frontend. Esfuerzo: L. Prioridad: 1 (primer PR, va solo).

## Historia

COMO dueña
QUIERO cargar los sabores de un producto con sus insumos extra
PARA venderlo como un solo producto con su costo real por sabor.

## Nombres

En el código el concepto se llama `Variant` (tablas, columnas, clases, componentes y códigos de error). En pantalla sigue diciendo "sabor", y los insumos agregados se llaman "extras". Decisión de Gaspar vía principal-engineer (2026-12-13).

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** Claude Doc "Arquitectura sabores por producto toscana-pastry" de principal-engineer, https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, secciones Diseño transversal y US-SAB-01.
- Propuesta "Sabores por producto en toscana-pastry" (Claude Doc), decisiones D1 (precio por sabor), D2 (base más extras), D4 (sabor opcional), D6 (tope 10).
- `AGENTS.md`: precios derivados en cada lectura, `Decimal` con `ROUND_HALF_UP`, `extra="forbid"`, dominio sin imports de `data`.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `data/models.py:162` `ProductORM` y `:189` `RecipeItemORM`. No hay tablas de sabores.
  - `domain/models.py:211` `Product`: receta 1..30 líneas (`MAX_RECIPE_LINES`), insumo duplicado → `ValueError`; tags con tope 10 sin repetidos sin mayúsculas.
  - `api/v1/products/router.py:394` `GET /products/tags` declarado antes de `GET /{product_id}` (patrón para `GET /products/variants`). `_load_ingredients`, `_detail_response` y `_list_item` juntan insumos solo de `product.recipe` (hueco que cierra `ingredient_ids()`).
  - `api/v1/pricing/schemas.py:11-21`: `POST /pricing/preview` ya recibe líneas sueltas; el formulario manda base más extras sin cambiar la API.
  - Frontend: `modules/products/components/ProductFormPage.tsx`, `TagsInput.tsx` (patrón de pills), `RecipeEditor.tsx`, `ProductDetailPage.tsx`, `hooks/useProductDraft.ts`, `hooks/useCostPreview.ts`, `frontend/src/types/pricing.ts`.
  - Migraciones: `main` llega a `0026`, #118 agrega `0027`. Esta historia usa `0028` (revisar al mergear).

## Specs

- S1. Migración `0028_product_variants.sql` con la cabecera del repo: tablas `product_variants` (id, product_id FK, name 2..40, position, available, timestamps, `deleted_at`; único `(product_id, id)`; índice único parcial `(product_id, lower(name)) WHERE deleted_at IS NULL`) y `variant_recipe_items` (misma forma que `recipe_items`, FK a `product_variants` con `ON DELETE CASCADE`). Sin RLS (catálogo, como `products`). Grants a `toscana_app`. SQL completo en la arquitectura.
- S2. ORM: `ProductVariantORM`, `VariantRecipeItemORM`; `ProductORM.variants` con `selectin`, sin borrados, ordenada por `position`.
- S3. Dominio (`domain/variants.py` nuevo y `domain/models.py`): `Variant` (frozen: `id`, `name`, `available`, `position`, `extras: tuple[RecipeItem, ...]`); `Product.variants: tuple[Variant, ...] = ()`. Invariantes en `Product.__post_init__`: máximo 10 sabores, nombre 2..40 sin espacios sobrantes, nombres únicos sin distinguir mayúsculas, receta efectiva válida por sabor (extra que repite un insumo de la base → `ValueError`; base + extras ≤ 30 líneas). Mensajes en español.
- S4. Dominio: `Product.ingredient_ids()` (base + extras de todos los sabores) reemplaza las recolecciones a mano; `resolve_variant(product, variant_id)` con `VariantError(code, message)` y 4 códigos (`variant_required`, `variant_not_allowed`, `variant_not_found`, `variant_not_available`); `with_variant(product, variant)` devuelve un `Product` con receta = base + extras y `variants=()`. `derive_product_price`, `price_order_item`, `plan_order_deductions` y `unit_product_cost` no cambian.
- S5. Repositorio: en `create`/`update`, upsert de sabores por `id`; los que faltan en el payload quedan con `deleted_at` (borrado lógico siempre); los extras se reemplazan como hoy la receta; un solo commit.
- S6. Use cases `product_assembly` y `update_product` cargan insumos con `ingredient_ids()`. Publicar queda bloqueado (`ProductPublishBlockedError`) si el precio de la base o de algún sabor disponible está incompleto.
- S7. Si #123 está mergeado: `_lock_live_ingredients` y `_active_recipe_exists` también miran `variant_recipe_items` de sabores y productos no borrados.
- S8. API admin: `ProductCreate`/`ProductUpdate` con `variants: list[VariantInput] = []`, `VariantInput(id: str | None, name, available, extras: list[RecipeItemInput])`, `extra="forbid"`, máximo 10. `ProductDetailResponse.variants[]` con costo y precio por audiencia de cada sabor (derivados). `ProductListItem.variant_count`. Errores de admin con `detail` en español y 422.
- S9. `GET /products/variants`: nombres de sabores ya usados en otros productos (sin borrados), para sugerir. Solo admin; declarado antes de `GET /{product_id}`.
- S10. Frontend: `VariantsEditor` en `modules/products/components` (pills con sugerencias siguiendo `TagsInput`; por sabor, switch "Disponible" y extras reutilizando `RecipeEditor`), integrado en `ProductFormPage` y `useProductDraft`. `useCostPreview` muestra costo por sabor vía `POST /pricing/preview`. `ProductDetailPage` lista los sabores. Nada se guarda hasta "Guardar".

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | DB | Migración 0028 y ORM de sabores (S1, S2) | `backend/migrations/0028_product_variants.sql`, `data/models.py`, `tests/integration/data/test_migration_0028.py` | — | El test aplica la migración en Postgres: tablas, único `(product_id, id)`, índice único parcial por `lower(name)`, cascade de extras, grants | pending |
| T2 | backend (dominio) | `Variant`, `Product.variants` e invariantes (S3) | `domain/variants.py` (nuevo), `domain/models.py` | — | Unit: 11 sabores, nombre de 1 o 41 caracteres, "chocolate" con "Chocolate", extra que repite insumo de la base y base + extras > 30 → `ValueError`; 0 sabores válido | pending |
| T3 | backend (dominio) | `ingredient_ids`, `resolve_variant`, `VariantError` y `with_variant` (S4) | `domain/variants.py`, `domain/models.py` | T2 | Unit: receta fusionada; los 4 códigos; `ingredient_ids` incluye un insumo que solo está en un extra; precio de base $1.000 + cacao $200 con `derive_product_price(with_variant(...))`; sin sabor, resultados idénticos a hoy; cobertura de dominio > 90 % | pending |
| T4 | backend (data) | Repositorio de productos con sabores, extras y borrado lógico (S5) | `data/repositories/sql_product_repository.py` | T1, T2 | Integración: crear, editar (alta, baja, renombre), leer; el sabor quitado queda con `deleted_at`; borrar uno y crear otro con el mismo nombre funciona; intercambiar nombres de dos sabores en un guardado no choca con el índice (o queda documentado como limitación) | pending |
| T5 | backend | Use cases con `ingredient_ids()` y bloqueo de publicación (S6) | `domain/use_cases/product_assembly.py`, `update_product.py` | T3, T4 | Integración: publicar con un sabor disponible de precio incompleto → bloqueado; insumo usado solo por un extra se carga y el precio queda completo | pending |
| T6 | backend | Guard de borrado de insumos con sabores (S7), solo si #123 ya está en `main` | `_lock_live_ingredients`, `_active_recipe_exists` (archivos de #123) | T4 | Integración: no se puede borrar un insumo usado solo por un sabor vivo; sí si el sabor está borrado | pending |
| T7 | backend (API) | Esquemas y rutas de admin con `variants` (S8) | `api/v1/products/schemas.py`, `api/v1/products/router.py` (`_load_ingredients`, `_detail_response`, `_list_item`) | T5 | Integración: alta con 3 sabores → 201 y detalle con costo y precio por sabor; sabor 11, nombre repetido o campo extra → 422 en español; `negocio` y `cliente` → 403; producto sin sabores responde igual que hoy más `variant_count: 0` | pending |
| T8 | backend (API) | `GET /products/variants` (S9) | `api/v1/products/router.py`, repositorio | T4 | Integración: nombres únicos sin borrados; 403 para `negocio` y `cliente`; no lo captura `/{product_id}` | pending |
| T9 | frontend | Tipos, esquema y service con `variants` | `frontend/src/types/pricing.ts`, `modules/products/schema.ts`, `service.ts` (+ tests) | T7 (contrato) | Vitest: el esquema rechaza 11 sabores, vacíos, repetidos sin mayúsculas y > 40 caracteres | pending |
| T10 | frontend | `VariantsEditor` con pills, sugerencias, switch "Disponible" y extras (S10) | `modules/products/components/VariantsEditor.tsx` (nuevo, + test) | T9, T8 | RTL: Enter y coma agregan; repetido avisa; con 10 se deshabilita con "Máximo alcanzado"; quitar se usa con teclado ("Quitar sabor Chocolate") | pending |
| T11 | frontend | Integración en el formulario y costo por sabor en vivo (S10) | `ProductFormPage.tsx`, `hooks/useProductDraft.ts`, `hooks/useCostPreview.ts` (+ tests) | T10 | RTL: cambiar un extra recalcula el costo del sabor vía preview (sin cálculo local); el borrador guarda los sabores; nada llega a la API antes de "Guardar" | pending |
| T12 | frontend | Detalle de producto del admin con sabores | `modules/products/components/ProductDetailPage.tsx` (+ test) | T7 | RTL: 2 sabores → 2 filas con su precio; sin sabores igual que hoy | pending |
| T13 | e2e | Admin crea un producto con 2 sabores y lo ve en el detalle | `backend/e2e/` | T7 | El e2e pasa | pending |
| T14 | docs | Endpoints y spec de producto | `docs/specs/api_endpoints.md`, `docs/specs/p04_product_detail.md` | T7, T8 | Rutas y campos nuevos documentados | pending |

## DoD

- [ ] TDD por tarea: test rojo antes de cada cambio.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit` y `npx eslint src` verdes.
- [ ] Ningún precio se guarda ni se calcula en el frontend.
- [ ] Nombres de código con `Variant`; textos de pantalla con "sabor".
- [ ] Topes (10 sabores, 40 caracteres, 30 líneas) como constantes con nombre, iguales en backend y frontend; mensajes en español.
- [ ] Producto sin sabores: mismas respuestas que hoy (tests actuales sin cambios).
- [ ] Test de la migración 0028 en Postgres.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Antes de empezar: mergear #118 → #121 → #123, y #115, #119 y #120 (tocan los mismos archivos).
- Primera del backlog. US-SAB-06 y US-SAB-02 arrancan sobre esta.

## Preguntas abiertas

- PS5 (Gaspar): un extra que repite un insumo de la base, ¿se suma o se rechaza? ¿Cuántas líneas extra por sabor? La arquitectura recomienda rechazarlo (422) con tope base + extras = 30 líneas, y así está en T2. Si Gaspar elige sumar, cambian T2 y T3.
- Alcance de `Variant` (Gaspar, no frena): hoy un sabor solo suma extras a la base. Variantes que cambian cantidades de la base (por ejemplo, tamaños) necesitarían otro modelo; la arquitectura no lo agrega ahora.

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T9 a T12) las toma frontend-developer; las de backend, DB y e2e, backend-developer.
- Arquitectura (2026-12-13): borrado lógico siempre; dos migraciones (0028 en esta historia, 0029 en US-SAB-06).

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde la propuesta.
- L2 (2026-12-13): Gaspar respondió PS9.
- L3 (2026-12-13): alineado con la arquitectura de principal-engineer: nombres `Variant`, migración 0028, `ingredient_ids()`, `resolve_variant`/`with_variant`, bloqueo de publicación, guard de #123, endpoint de sugerencias `GET /products/variants`, componente `VariantsEditor` y e2e. PS10 pasó a US-SAB-04.
