# US-SAB-06 — Sabor en las líneas de carrito, pedido y presupuesto

Objetivo: agregar `variant_id` y `variant_name` a las líneas de carrito, pedido y presupuesto, y a sus dominios y repositorios, sin cambiar ninguna pantalla. Todo lo nuevo es nullable, así que lo que existe (productos sin sabores, carritos, pedidos y presupuestos viejos) sigue igual.
Branch: sugerida `feat/us-sab-06-compatibilidad`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: DB, backend. Esfuerzo: M. Prioridad: 2 (después de 01, en paralelo con US-SAB-02).

## Historia

COMO dueña
QUIERO que los productos y pedidos de hoy sigan funcionando
PARA activar los sabores de a poco.

## Nombres

Código con `Variant` (`variant_id`, `variant_name`, `display_name`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, secciones Modelo de datos (migración 0029), Dominio y US-SAB-06.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `data/models.py:639` `CartItemORM`: PK `(user_id, product_id)`.
  - `data/models.py:742` `OrderItemORM` (portal y admin) y `:263` `BudgetItemORM`: sin sabor; guardan nombre y snapshot.
  - `domain/order.py:40` `OrderItem` (portal), `domain/orders.py:94` `OrderItem` (admin), `domain/budgets.py` `BudgetItem`; dos mappers en `sql_order_repository.py` (`_to_domain`, `_order_to_domain`) y `_add_items`.
  - `data/repositories/sql_cart_repository.py`: `get_state`, `upsert_item` (reemplaza la cantidad), `remove_item`, `delete_lines` por `(user_id, product_id)`.
  - `backend/migrations/0018_rls_role_policies.sql`: RLS de `cart_items` usa solo `user_id`; cambiar la PK no toca las políticas.
  - `data/pdf/client.py` `budget_pdf_payload`, `domain/pdf.py` `budget_content_hash`, `api/v1/orders/router.py` `_whatsapp_message`.
  - Los tests construyen tablas con `create_all`, no con las migraciones (`AGENTS.md`, "Known traps").

## Specs

- S1. Migración `0029_variant_lines.sql`: `cart_items` suma `id VARCHAR NOT NULL DEFAULT gen_random_uuid()::text` (backfill y compatibilidad con el código viejo en la ventana de deploy) y `variant_id` nullable; la PK pasa a `id`; único `(user_id, product_id, variant_id) NULLS NOT DISTINCT`; FK compuesta `(product_id, variant_id)` a `product_variants (product_id, id)`. `order_items` y `budget_items` suman `variant_id` y `variant_name VARCHAR(40)` nullable, sin FK (son snapshot). SQL completo en la arquitectura. El nombre real de la PK actual se confirma con `\d cart_items` en prod antes de correrla.
- S2. ORM: `CartItemORM.id`, `variant_id`, `UniqueConstraint(..., postgresql_nulls_not_distinct=True)`, `ForeignKeyConstraint` compuesta; `OrderItemORM` y `BudgetItemORM` con `variant_id` y `variant_name`.
- S3. Dominio (movido acá desde 04, 05 y 07 para que no se pisen): `variant_id` y `variant_name` opcionales en los dos `OrderItem` y en `BudgetItem`, con propiedad `display_name` ("Budín mediano · Chocolate" con sabor; el nombre a secas sin sabor).
- S4. Repositorios de pedidos y presupuestos leen y escriben las columnas en los dos mappers, `_add_items` y `sql_budget_repository.py`. `_snapshot_to_json` de las versiones de presupuesto agrega `variant_id`/`variant_name` (aditivo; versiones viejas se leen con NULL).
- S5. Repositorio de carrito: `get_state` devuelve líneas `(line_id, product_id, variant_id, qty)`. Métodos por clave `(user_id, product_id, variant_id)`: `get_line`, `set_qty` (reemplaza, para los botones +/-), `add_qty` (suma con tope 999, para PS1), `remove_line(line_id)`. Ninguno hace commit; lo hace el router.
- S6. `api/v1/cart/router.py` se adapta a la nueva forma de `get_state` sin cambiar el contrato de la API.
- S7. `display_name` se usa ya en `_whatsapp_message`, `budget_pdf_payload` y `budget_content_hash`. Sin sabor da el nombre de siempre, así que el hash de presupuestos viejos no cambia.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | DB | Migración 0029 y ORM de líneas (S1, S2) | `backend/migrations/0029_variant_lines.sql`, `data/models.py`, `tests/integration/data/test_migration_0029.py` | US-SAB-01 T1 | El test aplica la migración sobre carritos existentes: backfill de `id`, PK nueva, dos líneas del mismo producto con sabores distintos permitidas y dos sin sabor rechazadas, sabor de otro producto rechazado por la FK; `test_rls_policies.py` pasa con 0029 cargada | pending |
| T2 | backend (dominio) | `variant_id`, `variant_name` y `display_name` en los dos `OrderItem` y en `BudgetItem` (S3) | `domain/order.py`, `domain/orders.py`, `domain/budgets.py` | — | Unit: `display_name` con y sin sabor | pending |
| T3 | backend (data) | Mappers de pedidos con sabor (S4) | `data/repositories/sql_order_repository.py` (`_to_domain`, `_order_to_domain`, `_add_items`) | T1, T2 | Integración: round-trip de ítems con y sin sabor en los dos mappers | pending |
| T4 | backend (data) | Presupuestos y versiones con sabor (S4) | `data/repositories/sql_budget_repository.py` (`_snapshot_to_json`) | T1, T2 | Integración: round-trip con sabor; versión vieja sin `variant_id` se lee como NULL | pending |
| T5 | backend (data) | Repositorio de carrito por línea (S5) | `data/repositories/sql_cart_repository.py` | T1 | Integración: `add_qty` suma y respeta 999; `set_qty` reemplaza; `remove_line` borra solo esa línea; ningún método hace commit | pending |
| T6 | backend (API) | Router de carrito adaptado sin cambiar el contrato (S6) | `api/v1/cart/router.py` | T5 | La suite actual de carrito pasa sin cambios | pending |
| T7 | backend | `display_name` en WhatsApp, PDF y hash de presupuesto (S7) | `api/v1/orders/router.py` (solo `_whatsapp_message`), `data/pdf/client.py`, `domain/pdf.py` | T2 | Unit: `budget_content_hash` igual para un presupuesto sin sabores; integración: WhatsApp con sabor dice "2 x Budín mediano · Chocolate" | pending |
| T8 | backend (test) | Regresión sin sabores | suites de carrito, pedidos portal y admin, presupuestos y tienda | T3 a T7 | `uv run pytest -q` y `python backend/e2e/run.py` verdes sin tocar tests existentes; precios de `negocio` y `cliente` idénticos | pending |
| T9 | docs | Checklist de deploy en el PR | cuerpo del PR | T1 | Lista: confirmar el nombre de la PK con `\d cart_items`, correr 0029 antes del código | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` y `python backend/e2e/run.py` verdes.
- [ ] Ningún test existente modificado para hacerlo pasar.
- [ ] Test de la migración 0029 en Postgres, con RLS verificado.
- [ ] "Deploy checklist" en el PR.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 T1 (la FK compuesta necesita `product_variants`). No puede ir en paralelo con 01.
- Bloquea US-SAB-03, 04, 05 y 07.
- Choca con #121 (`create_full_from_budget`) y #120 (`pdf/client.py`): mergearlos antes.

## Preguntas abiertas

- Ninguna propia. Las decisiones de Gaspar no frenan esta historia (la arquitectura sirve para cualquier respuesta).

## Preguntas resueltas

- Arquitectura (2026-12-13): dos migraciones (0028 en US-SAB-01 y 0029 acá); el cambio de clave de `cart_items` usa `id` con default para no perder carritos y no toca las políticas de RLS.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): alineado con la arquitectura: nombres `variant_*`, migración 0029 con FK compuesta, campos de dominio y mappers de pedido y presupuesto movidos acá desde 04, 05 y 07, métodos `set_qty`/`add_qty`/`remove_line` del carrito y `display_name` en WhatsApp, PDF y hash. Va después de 01 y en paralelo con 02.
