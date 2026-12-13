# US-SAB-01 — Sabores en el admin de productos

Objetivo: que la dueña cargue hasta 10 sabores por producto, cada uno con sus insumos extra sobre la receta base, y vea el costo y el precio de cada sabor en vivo.
Branch: sugerida `feat/us-sab-01-admin-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: DB, backend, frontend. Esfuerzo: L. Prioridad: 1 (fundación de todo el backlog).

## Historia

COMO dueña
QUIERO cargar los sabores de un producto con sus insumos extra
PARA venderlo como un solo producto con su costo real por sabor.

## Fuente de verdad

- Propuesta "Sabores por producto en toscana-pastry" (Claude Doc), secciones Propuesta, Modelo de datos, Cambios de API, Carga de sabores en el admin y US-SAB-01. Decisiones D1 (precio por sabor), D2 (base más extras), D4 (sabor opcional), D6 (tope 10), D8 (nombre "sabor").
- `AGENTS.md`: precios derivados en cada lectura, `Decimal` con `ROUND_HALF_UP`, `extra="forbid"`, dominio sin imports de `data`.
- Código verificado en `main` (c6f2c36), rutas bajo `backend/src/` salvo que se indique:
  - `data/models.py:162` `ProductORM` y `:189` `RecipeItemORM`. No hay tablas de sabores.
  - `domain/models.py:211` `Product`: receta 1..30 líneas (`MAX_RECIPE_LINES`), insumo duplicado en la receta → `ValueError`; tags con el mismo patrón de tope y duplicado sin mayúsculas (`MAX_PRODUCT_TAGS = 10`).
  - `domain/product_price.py:27` `derive_product_price` y `domain/order_pricing.py:27` `price_order_item` recorren `product.recipe`.
  - `api/v1/products/schemas.py:22,36` `ProductCreate`/`ProductUpdate` con `extra="forbid"`; `:99` `ProductDetailResponse`.
  - `api/v1/products/router.py:394` `GET /products/tags` está declarado antes de `GET /{product_id}` (patrón para `GET /products/flavors`).
  - `api/v1/pricing/schemas.py:11-21`: `POST /pricing/preview` ya recibe `line_items` con precio por unidad. El formulario puede mandar base más extras sin cambiar la API (`frontend/src/modules/products/hooks/useCostPreview.ts`).
  - Frontend: `modules/products/components/ProductFormPage.tsx` (622 líneas), `TagsInput.tsx` (patrón de pills, 116 líneas), `RecipeEditor.tsx`, `hooks/useProductDraft.ts` (borrador local), `schema.ts`, `types.ts`, `service.ts`.
  - Migraciones: `main` llega a `0026`; el PR #118 usa `0027`. Tomar el número libre al implementar.

## Specs

- S1. Tablas `product_flavors` (id, product_id FK, name 2..40, position, available bool, deleted_at; único por `product_id` + `lower(name)` entre no borrados) y `flavor_recipe_items` (id, flavor_id FK, ingredient_id, qty, unit, position).
- S2. Dominio: `Flavor` (frozen) y `Product.flavors: tuple[Flavor, ...]`, máximo 10, nombre 2..40, sin repetidos sin importar mayúsculas. Función pura `recipe_for(product, flavor_id)` = base + extras. Producto sin sabores: `recipe_for(product, None)` = receta base, sin cambios.
- S3. `derive_product_price` y `price_order_item` reciben el sabor y usan `recipe_for`. Sin sabor, el resultado es idéntico al de hoy.
- S4. Admin: `ProductCreate`/`ProductUpdate` aceptan `flavors: [{id?, name, available, recipe_extra: [RecipeItemInput]}]`, máximo 10, `extra="forbid"`. `ProductDetailResponse` devuelve cada sabor con su desglose de costo. Nuevo `GET /products/flavors` con los nombres ya usados (solo admin).
- S5. Quitar un sabor que tiene pedidos o presupuestos lo marca borrado (`deleted_at`); esos registros siguen mostrando el nombre copiado.
- S6. Formulario: sección "Sabores" con pills (input "Agregar sabor" con sugerencias; Enter, coma o "Agregar" crean la pill; cruz quita; tocar abre panel con switch "Disponible" e insumos extra con `RecipeEditor`; costo por sabor en vivo con `POST /pricing/preview` mandando base más extras). Con 10 sabores el input se deshabilita con "Máximo alcanzado". Nada se guarda hasta "Guardar".

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | DB | Migración de `product_flavors` y `flavor_recipe_items` (S1) con su test | `backend/migrations/00NN_product_flavors.sql`, `data/models.py`, `tests/integration/data/test_migration_00NN.py` | — | El test aplica la migración en Postgres: tablas creadas, índice único parcial por nombre en minúsculas, grants y RLS coherentes con `0018` y el `0027` del PR #118 | pending |
| T2 | backend (dominio) | `Flavor`, `Product.flavors` y validaciones (S2) | `domain/models.py` | — | Unit: 11 sabores, nombre de 1 o 41 caracteres y "chocolate" con "Chocolate" → `ValueError`; 0 sabores válido | pending |
| T3 | backend (dominio) | `recipe_for` y precio por sabor (S2, S3) | `domain/product_price.py`, `domain/order_pricing.py` (o módulo nuevo en `domain/`) | T2, PS5 | Unit: base $1.000 + cacao $200 → costo del sabor $1.200 antes de margen; sin sabor el resultado es igual al de hoy (tests actuales verdes); cobertura de dominio > 90 % | pending |
| T4 | backend (data) | Repositorio de productos lee y escribe sabores y extras, con borrado lógico (S5) | `data/repositories/sql_product_repository.py` | T1, T2 | Integración: crear, editar (alta, baja, renombre) y leer; quitar un sabor referenciado deja `deleted_at` y no lo devuelve en la tienda | pending |
| T5 | backend (API) | Esquemas y rutas de admin con sabores (S4) | `api/v1/products/schemas.py`, `api/v1/products/router.py`, `domain/use_cases/product_assembly.py`, `create_product.py`, `update_product.py` | T3, T4 | Integración: alta con 3 sabores → 201 con desglose por sabor; sabor 11, nombre repetido o campo extra → 422 con `detail` en español; `negocio` y `cliente` → 403 | pending |
| T6 | backend (API) | `GET /products/flavors` con nombres usados (S4) | `api/v1/products/router.py` (antes de `/{product_id}`), repositorio | T4 | Integración: devuelve nombres únicos sin borrados; 403 para `negocio` y `cliente`; ruta no capturada por `/{product_id}` | pending |
| T7 | frontend | Tipos, esquema zod y service con `flavors` | `modules/products/types.ts`, `schema.ts`, `service.ts` (+ tests) | T5 (contrato) | Vitest: el esquema rechaza 11 sabores, vacíos, repetidos sin mayúsculas y > 40 caracteres | pending |
| T8 | frontend | Componente `FlavorsInput` de pills con sugerencias, a partir del patrón de `TagsInput` (S6) | `modules/products/components/FlavorsInput.tsx` (+ test) | T7, T6 | RTL: Enter y coma agregan; repetido muestra "Ese sabor ya está cargado"; con 10 queda deshabilitado con "Máximo alcanzado"; la cruz se usa con teclado y dice "Quitar sabor Chocolate" | pending |
| T9 | frontend | Panel del sabor (switch "Disponible" e insumos extra con `RecipeEditor`) y costo por sabor en vivo | `ProductFormPage.tsx`, `hooks/useCostPreview.ts`, `hooks/useProductDraft.ts` | T8 | RTL: cambiar un extra recalcula el costo del sabor vía preview (sin cálculo local); el borrador local guarda los sabores; nada llega a la API antes de "Guardar" | pending |
| T10 | frontend | Detalle de producto del admin muestra los sabores con su costo | `modules/products/components/ProductDetailPage.tsx` | T5 | RTL: un producto con 2 sabores muestra 2 filas con su precio; sin sabores se ve como hoy | pending |
| T11 | docs | Endpoints y spec de producto | `docs/specs/api_endpoints.md`, `docs/specs/p04_product_detail.md` | T5, T6 | Rutas y campos nuevos documentados | pending |

## DoD

- [ ] TDD por tarea: test rojo antes de cada cambio.
- [ ] `uv run pytest -q`, `npm test`, `npx tsc --noEmit` y `npx eslint src` verdes.
- [ ] Ningún precio se guarda ni se calcula en el frontend.
- [ ] Topes (10 sabores, 40 caracteres) como constantes con nombre, iguales en backend y frontend; mensajes en español.
- [ ] Producto sin sabores: mismas respuestas que hoy (tests actuales sin cambios).
- [ ] Test de migración en Postgres.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Primera del backlog: US-SAB-02, 03, 04, 05, 06 y 07 dependen de T1 a T4.
- Comparte `api/v1/products/router.py` con los PRs abiertos #115 (US-SEC-07), #119 (US-SEC-06) y #120 (US-SEC-10), y `domain/models.py` con #123 (US-SEC-09). Empezar después de esos merges o rebasear.

## Preguntas abiertas

- PS5 (Gaspar): si un sabor suma un insumo que ya está en la base (más azúcar), ¿se suma a la cantidad de la base o se rechaza como hoy se rechazan los insumos repetidos? ¿Cuántas líneas extra puede tener un sabor?
- PS10 (Gaspar): si se quitan todas las pills de un producto que está en carritos con sabor, ¿esas líneas se borran del carrito (como hoy un producto borrado) o quedan marcadas "No disponible"?
- Para arquitectura: borrado lógico siempre o solo si el sabor tiene pedidos o presupuestos; una o dos migraciones para el backlog (ver US-SAB-06 T1).

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T7 a T10) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master desde la propuesta. Diferencia con la propuesta: el preview de precio ya acepta líneas sueltas, así que no hace falta cambiar `POST /pricing/preview`; el formulario manda base más extras.
- L2 (2026-12-13): Gaspar respondió PS9: frontend-developer toma las tareas de frontend.
