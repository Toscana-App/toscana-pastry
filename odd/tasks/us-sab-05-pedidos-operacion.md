# US-SAB-05 — Pedidos de admin, resumen semanal y exportes

Objetivo: que la dueña cargue y edite pedidos del admin con sabor por ítem, que el resumen semanal sume una vista por producto y sabor junto a la lista por pedido de hoy, y que el CSV de pedidos tenga una fila por ítem.
Branch: sugerida `feat/us-sab-05-pedidos-operacion`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`, tests de `pdfgenerator/`.
Capas: DB (solo si hace falta), backend, frontend. Esfuerzo: L. Prioridad: 3 (carril admin, en paralelo con el carril portal).

## Historia

COMO dueña
QUIERO ver el sabor en cada ítem del pedido y en el resumen semanal
PARA producir lo correcto y descontar el stock real.

## Nombres

Código con `Variant` (`variant_id`, `VariantSelect`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, sección US-SAB-05 (incluye la consulta SQL del resumen).
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/orders/schemas.py:121` `OrderItemInput` con `extra="forbid"`.
  - `api/v1/orders/router.py`: `create_order`, `preview_order`, `update_order`, `_load_products`, `_price_items`, `weekly_summary` (un `WeeklyItem` por pedido), `weekly_summary_pdf`, `_orders_csv_rows` (una fila por pedido), `export_orders`.
  - `domain/use_cases/order_stock_effects.py`: usa el snapshot de cada ítem.
  - Índices existentes: `ix_orders_date_status (date, status)` e índice de `order_items.order_id`.
  - Frontend: `modules/orders/components/OrderWizard.tsx`, `OrderDetailPage.tsx`, `WeeklySummaryView.tsx`, `modules/orders/types.ts`, `schema.ts`, `service.ts`; `modules/invoicing/components/InvoiceDialog.tsx` (arma la descripción de la factura).

## Specs

- S1. `create_order`, `update_order` y `preview_order`: `items[].variant_id` opcional. `_load_products` y `_price_items` aplican `resolve_variant` + `with_variant`. Errores en español con 422 ("El producto Budín mediano requiere elegir un sabor").
- S2. Stock: el snapshot guarda la receta efectiva; confirmar descuenta base + extras y cancelar devuelve lo mismo, sin cambiar `order_stock_effects.py`.
- S3. Resumen semanal por producto y sabor (PS2): la agregación en Python sobre `_fetch_all_orders` pasa a una consulta agrupada en el repositorio (pedidos `confirmed`, `preparing`, `pending_delivery`, `delivered` de la semana; grupo por `product_id, variant_id`; filas producto · sabor · cantidad · pedidos; ordenadas por producto y sabor, sin sabor primero). No reemplaza nada (PS11): la lista por pedido y los totales de la semana (total, cobrado y sin cobrar) quedan como hoy, y la vista por producto y sabor se agrega en la misma pantalla y en el mismo PDF (`render_weekly` y plantilla `report.py` de pdfgenerator). En el JSON, los campos de hoy no cambian y las filas nuevas van en un campo nuevo, así el contrato sigue compatible.
- S4. Índice (PS2, confirmado por Gaspar: agregarlo si hace falta para optimizar las consultas del reporte): no se agrega de entrada. Si `EXPLAIN ANALYZE` en el PR muestra un seq scan sobre `order_items`, se crea `ix_order_items_order_product_variant (order_id, product_id, variant_id)` en una migración `0030`.
- S5. CSV de pedidos con una fila por ítem (PS3): id de pedido, cliente, fecha, estado, pago, método, producto, sabor, cantidad, precio unitario, subtotal, total del pedido. Todo con `csv_safe` de #115. El PDF de exporte de pedidos no cambia.
- S6. Frontend: `VariantSelect` nuevo y compartido con 07; `OrderWizard` lo usa por ítem cuando el producto tiene sabores; `OrderDetailPage` muestra el sabor; `WeeklySummaryView` muestra la lista por pedido y los totales como hoy, más las filas nuevas; `InvoiceDialog` precarga la descripción con el sabor.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (API) | Alta, edición y preview con `variant_id` (S1) | `api/v1/orders/router.py` (`create_order`, `update_order`, `preview_order`, `_load_products`, `_price_items`), `schemas.py` | US-SAB-06 T3, US-SAB-01 T3 | Integración: pedido de 2 chocolate guarda sabor y snapshot con extras; preview con precio por sabor; producto con sabores sin `variant_id` → 422 en español; editar la receta del sabor después no cambia el pedido | pending |
| T2 | backend | Stock con receta efectiva (S2) | test sobre `order_stock_effects.py` y el router de estado | T1 | Integración: confirmar 2 chocolate baja base y cacao por 2; cancelar devuelve lo mismo | pending |
| T3 | backend (data) | Consulta agrupada del resumen semanal (S3) | `data/repositories/sql_order_repository.py` | US-SAB-06 T3 | Integración: semana vacía → lista vacía; 2 chocolate y 1 vainilla en dos pedidos → dos filas con cantidad y pedidos; mismo producto con y sin sabor → dos filas, sin sabor primero; pedido cancelado no suma | pending |
| T4 | backend (API) | Resumen semanal en JSON y PDF (S3) | `api/v1/orders/router.py` (`weekly_summary`, `weekly_summary_pdf`), `data/pdf/client.py`, `pdfgenerator/.../report.py` | T3 | Integración: la respuesta trae la lista por pedido y los totales igual que hoy (los tests actuales del resumen pasan sin cambios) más las filas producto · sabor · cantidad · pedidos; el PDF muestra las dos partes | pending |
| T5 | DB | Índice solo si `EXPLAIN ANALYZE` lo pide (S4) | `backend/migrations/0030_*.sql` y `data/models.py` solo si hace falta | T3 | En el PR queda el plan de `EXPLAIN ANALYZE` en Postgres; si hay seq scan sobre `order_items`, la migración 0030 con su test y el plan nuevo usando el índice | pending |
| T6 | backend (API) | CSV con una fila por ítem (S5) | `api/v1/orders/router.py` (`_orders_csv_rows`, `export_orders`) | T1 | Unit: armado de filas. Integración: pedido de 2 ítems → 2 filas con las columnas de S5; textos con `csv_safe`; pedido viejo sin sabor → sabor vacío | pending |
| T7 | frontend | Tipos, esquema y service de pedidos con `variant_id` | `modules/orders/types.ts`, `schema.ts`, `service.ts` (+ tests) | T1 (contrato) | Vitest: el esquema acepta `variant_id` y lo exige cuando el producto tiene sabores | pending |
| T8 | frontend | `VariantSelect` compartido (S6) | `modules/orders/components/VariantSelect.tsx` (nuevo, + test) | T7 | RTL: lista los sabores disponibles del producto; usable con teclado | pending |
| T9 | frontend | Sabor por ítem en alta, edición y detalle (S6) | `OrderWizard.tsx`, `OrderDetailPage.tsx` (+ tests) | T8 | RTL: producto con sabores pide sabor; dos ítems del mismo producto con sabores distintos; producto sin sabores igual que hoy; el detalle dice "Budín mediano · Chocolate" | pending |
| T10 | frontend | Resumen semanal y factura con sabor (S6) | `WeeklySummaryView.tsx`, `modules/invoicing/components/InvoiceDialog.tsx` (+ tests) | T4, T7 | RTL: la lista por pedido y los totales se ven como hoy y debajo las filas producto · sabor con cantidad y pedidos; la descripción precargada de la factura lleva el sabor | pending |
| T11 | e2e | Admin carga un pedido con sabor y lo ve en el resumen semanal | `backend/e2e/` | T4 | El e2e pasa | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` y tests de `pdfgenerator/` verdes.
- [ ] Pedidos viejos sin sabor se ven y exportan bien.
- [ ] Textos de usuario en CSV pasan por `csv_safe`.
- [ ] El PR avisa que el CSV cambia de formato (planillas que ya se usen).
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-06 (no de 03 ni 04).
- US-SAB-07 reutiliza `VariantSelect` (T8).
- `api/v1/orders/router.py` es el archivo con más PRs abiertos encima (#115, #119, #120, #121): mergearlos antes y tocar solo las funciones listadas.

## Preguntas abiertas

- Ninguna.

## Preguntas resueltas

- PS2 (Gaspar, 2026-12-13): el resumen semanal suma la vista por producto y sabor. Sobre el índice, Gaspar confirmó: "si es necesario agregarlo para optimizar las consultas para el reporte, agregalo". Queda como T5: índice en 0030 solo si `EXPLAIN ANALYZE` lo pide.
- PS11 (Gaspar, 2026-12-13): "No lo reemplaza, deben estar ambos". La lista por pedido y la vista por producto y sabor conviven; los totales de la semana siguen como hoy porque son parte de la vista actual (S3, T4, T10).
- PS3 (Gaspar, 2026-12-13): una fila por ítem en el CSV de pedidos.
- PS12 (arquitectura, 2026-12-13): el CSV lleva precio unitario, subtotal y total del pedido.
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T7 a T10) las toma frontend-developer; las de backend, DB y e2e, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS2, PS3 y PS9.
- L3 (2026-12-13): alineado con la arquitectura: nombres `variant_*`, consulta agrupada en el repositorio, índice en 0030 solo si hace falta, columnas del CSV, `VariantSelect` compartido y e2e. El `OrderItem` del admin y el WhatsApp con sabor pasaron a US-SAB-06.
- L4 (2026-12-13): Gaspar respondió PS11 (conviven la lista por pedido y la vista por sabor) y confirmó el índice de PS2. Cambian S3, S4, S6, T4 y T10.
