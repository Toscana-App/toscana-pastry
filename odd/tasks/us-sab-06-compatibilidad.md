# US-SAB-06 — Compatibilidad con lo existente

Objetivo: preparar carrito, pedidos y presupuestos para guardar el sabor de cada línea sin cambiar nada de lo que ya existe: productos sin sabores, carritos, pedidos y presupuestos anteriores siguen igual.
Branch: sugerida `feat/us-sab-06-compatibilidad`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: DB, backend. Esfuerzo: M. Prioridad: 2 (va antes de 02 a 05 y 07).

## Historia

COMO dueña
QUIERO que los productos y pedidos de hoy sigan funcionando
PARA activar los sabores de a poco.

## Fuente de verdad

- Propuesta, Modelo de datos (`cart_items`, `order_items`, `budget_items`), Impacto en stock, precio y datos existentes, y US-SAB-06.
- Código verificado en `main` (c6f2c36):
  - `backend/src/data/models.py:639` `CartItemORM`: clave primaria `(user_id, product_id)`, una línea por producto.
  - `data/models.py:742` `OrderItemORM` (compartida por portal y admin) y `:263` `BudgetItemORM`: sin sabor.
  - `data/repositories/sql_cart_repository.py`: `get_state`, `item_exists`, `upsert_item`, `remove_item` y `delete_lines` usan `(user_id, product_id)`.
  - `backend/migrations/0018_rls_role_policies.sql`: RLS sobre `cart_items` y `order_items`; el cambio de clave tiene que conservar las policies.
  - Los tests construyen tablas con `create_all`, no con las migraciones (`AGENTS.md`, "Known traps").

## Specs

- S1. `cart_items`: `id` propio, `flavor_id` nullable (FK a `product_flavors`), único `(user_id, product_id, flavor_id)` con NULL tratado como valor (Postgres 16 admite `NULLS NOT DISTINCT`).
- S2. `order_items` y `budget_items`: `flavor_id` y `flavor_name` nullable (el nombre es copia al momento del pedido o presupuesto).
- S3. Las filas existentes quedan con sabor nulo y se leen, cotizan y muestran igual que hoy. La migración no cambia precios ni stock.
- S4. Productos sin sabores se compran sin `flavor_id` y el admin los guarda sin pills.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | DB | Migración de columnas de línea (S1, S2) con su test | `backend/migrations/00NN_flavor_lines.sql`, `data/models.py`, `tests/integration/data/test_migration_00NN.py` | US-SAB-01 T1 | El test aplica la migración sobre datos de ejemplo: filas existentes con `flavor_id` nulo, clave nueva vigente, dos líneas del mismo producto con sabores distintos permitidas y dos con sabor nulo rechazadas, policies de RLS intactas | pending |
| T2 | backend (data) | Repositorio de carrito por línea `(producto, sabor)` sin cambiar el contrato actual | `data/repositories/sql_cart_repository.py` | T1 | Integración: carrito con una línea por producto creado antes de migrar se lee, edita y borra igual que hoy | pending |
| T3 | backend (data) | Repositorios de pedidos y presupuestos leen y escriben `flavor_id`/`flavor_name` | `data/repositories/sql_order_repository.py`, `sql_budget_repository.py` | T1 | Integración: pedido y presupuesto anteriores (sabor nulo) se leen sin errores | pending |
| T4 | backend (test) | Suite de regresión sin sabores cargados | `tests/integration/api/` (carrito, pedidos portal y admin, presupuestos, tienda) | T2, T3 | Suite completa y `python backend/e2e/run.py` verdes antes y después de migrar, sin tocar tests existentes; precios de `negocio` y `cliente` idénticos | pending |
| T5 | docs | Checklist de deploy (orden de migraciones) | cuerpo del PR | T1 | El PR lista los comandos en orden | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` y `python backend/e2e/run.py` verdes.
- [ ] Ningún test existente modificado para hacerlo pasar.
- [ ] Test de migración en Postgres, con RLS verificado.
- [ ] "Deploy checklist" en el PR.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 T1 (tabla `product_flavors`).
- Bloquea US-SAB-03, 04, 05 y 07, que escriben el sabor en las líneas.
- Las tareas de compatibilidad de cada US (producto sin sabores igual que hoy) siguen viviendo en esa US; esta deja la base y la regresión.

## Preguntas abiertas

- Para arquitectura: una migración con todo (productos y líneas) o dos (US-SAB-01 y esta); cómo cambiar la clave de `cart_items` en producción sin perder carritos ni policies.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. Se adelanta como prioridad 2 porque carrito, pedidos y presupuestos necesitan las columnas antes de mostrar sabores.
