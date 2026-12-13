# US-SAB-05 — Pedido con sabor en la operación

Objetivo: que la dueña cargue y edite pedidos del admin con sabor por línea, que el sabor aparezca en todas las salidas del pedido y que el stock se descuente y reintegre con la receta del sabor.
Branch: sugerida `feat/us-sab-05-pedidos-operacion`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`.
Capas: backend, frontend. Esfuerzo: L. Prioridad: 3 (carril admin, en paralelo con el carril portal).

## Historia

COMO dueña
QUIERO ver el sabor en cada ítem del pedido y en el resumen semanal
PARA producir lo correcto y descontar el stock real.

## Fuente de verdad

- Propuesta, Cambios de API (Pedidos), Cambios de frontend (Admin de pedidos y salidas), Impacto (Stock) y US-SAB-05. Decisión D5 (alcance incluye pedidos del admin).
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/orders/schemas.py:121` `OrderItemInput` (`product_id`, `qty`, `portions`, `note` ≤200), `extra="forbid"`; `domain/orders.py:94` `OrderItem` del admin.
  - `api/v1/orders/router.py`: `_price_items` (734), `create_order` (842), `preview_order` (883), `update_order` (1166), `_whatsapp_message` (768), `_orders_csv_rows` (985), `weekly_summary` (1018), `weekly_summary_pdf` (1055), `export_orders` (1101).
  - El resumen semanal hoy es **por pedido** (cliente, fecha, cantidad de ítems, total, pago); no agrupa por producto. El CSV de pedidos tiene una fila por pedido con la cantidad de ítems, sin productos.
  - `domain/use_cases/order_stock_effects.py`: descuento y reintegro desde el snapshot de cada ítem, sin cambios si el snapshot sale de la receta del sabor.
  - Factura: `api/v1/invoicing/schemas.py:11` `InvoiceItemInput.descripcion` la manda el frontend (`modules/invoicing/components/InvoiceDialog.tsx`).
  - Frontend: `modules/orders/components/OrderWizard.tsx`, `OrderDetailPage.tsx`, `WeeklySummaryView.tsx`, `modules/orders/types.ts`, `schema.ts`, `service.ts`, `weekly.service.ts`.

## Specs

- S1. `OrderItemInput` (alta y edición) acepta `flavor_id`; el ítem guarda `flavor_id` y `flavor_name`; precio y snapshot de la receta del sabor; mismos errores 422 que US-SAB-03.
- S2. Respuestas de pedido con `flavor_name`. Cambiar la receta del sabor después no cambia pedidos creados.
- S3. Salidas con "Producto · Sabor": detalle, WhatsApp, CSV, PDF y descripción de la factura.
- S4. El resumen semanal pasa a ser por producto y sabor (PS2): una fila por "Producto · Sabor" con las unidades de la semana, en la vista y en el PDF, en lugar de la lista por pedido. Los productos sin sabor van en una fila con su nombre solo.
- S6. El CSV de pedidos pasa a una fila por ítem (PS3): cada fila repite los datos del pedido y suma producto, sabor y cantidad.
- S7. Si la consulta del resumen por producto y sabor lo necesita, se agrega un índice en la base (PS2).
- S5. Confirmar descuenta base más extras; cancelar reintegra lo mismo.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | `OrderItem` del admin con sabor | `domain/orders.py` | US-SAB-01 T3 | Unit: ítem con sabor; sin sabor igual que hoy | pending |
| T2 | backend (API) | Alta, edición y preview con `flavor_id` (S1, S2) | `api/v1/orders/schemas.py`, `api/v1/orders/router.py` (`_price_items`, `create_order`, `preview_order`, `update_order`, `_detail_response`) | T1, US-SAB-06 T3 | Integración: pedido de 2 chocolate guarda sabor y snapshot con cacao; editar la receta del sabor después no cambia el pedido; los 4 errores 422 | pending |
| T3 | backend | Stock con receta del sabor (S5) | `domain/use_cases/order_stock_effects.py` (test), router de estado | T2 | Integración: confirmar 2 chocolate baja cacao y base por 2 budines; cancelar devuelve lo mismo | pending |
| T4 | backend | WhatsApp y CSV con sabor (S3) | `api/v1/orders/router.py` (`_whatsapp_message`, `_orders_csv_rows`) | T2 | Integración: el mensaje dice "2 x Budín mediano · Chocolate"; CSV con una fila por ítem (pedido de 2 ítems → 2 filas) con producto, sabor y cantidad, con `csv_safe` en los textos; pedido viejo sin sabor → sabor vacío | pending |
| T5 | backend | Resumen semanal por producto y sabor (S4), en JSON y PDF | `api/v1/orders/router.py` (`weekly_summary`, `weekly_summary_pdf`), `pdfgenerator/` si cambia la plantilla | T2 | Integración: 2 chocolate y 1 arándano en la semana, en dos pedidos de clientes distintos → filas "Budín mediano · Chocolate 2" y "Budín mediano · Arándano 1"; producto sin sabor → una fila con su nombre; pedidos cancelados no suman; el PDF muestra las mismas filas | pending |
| T6 | frontend | Tipos, esquema y service de pedidos con sabor | `modules/orders/types.ts`, `schema.ts`, `service.ts` (+ tests) | T2 (contrato) | Vitest: el esquema acepta `flavor_id` y lo exige cuando el producto tiene sabores | pending |
| T7 | frontend | Selector de sabor por línea en alta y edición | `modules/orders/components/OrderWizard.tsx`, `OrderDetailPage.tsx` (+ tests) | T6 | RTL: producto con sabores pide elegir sabor; dos líneas del mismo producto con sabores distintos; producto sin sabores igual que hoy | pending |
| T8 | frontend | Sabor en detalle, resumen semanal por producto y sabor y factura (S3, S4) | `OrderDetailPage.tsx`, `WeeklySummaryView.tsx`, `modules/invoicing/components/InvoiceDialog.tsx` (+ tests) | T5, T6 | RTL: el detalle y la descripción precargada de la factura dicen "Budín mediano · Chocolate"; el resumen semanal muestra una fila por producto y sabor con sus unidades | pending |
| T9 | DB | Índice para la consulta del resumen semanal por producto y sabor, solo si hace falta (S7) | `backend/migrations/00NN_*.sql` (número libre desde 0028, después de US-SAB-06 T1), `backend/src/data/models.py` | T5 | Con `EXPLAIN ANALYZE` en Postgres sobre una semana con datos: si la consulta recorre toda la tabla de ítems, se agrega el índice y el plan lo usa; si no hace falta, se deja anotado en el Log con el plan. Test de la migración en Postgres | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Pedidos viejos sin sabor se ven y exportan igual que hoy.
- [ ] Textos de usuario en CSV pasan por `csv_safe` (PR #115).
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 y US-SAB-06. No depende del carril portal (02 a 04).
- US-SAB-07 T5 (conversión de presupuesto a pedido) usa T1 y T2.
- `api/v1/orders/router.py` lo tocan #115, #119, #120, #121 y #123.

## Preguntas abiertas

- PS11 (Gaspar, no frena): el resumen semanal hoy también muestra los totales de plata de la semana (total, cobrado y sin cobrar). Propuesta: se mantienen arriba de las filas por producto y sabor. ¿Va así?
- PS12 (Gaspar, no frena): en el CSV por ítem, ¿la columna de plata es el total de la línea o el del pedido? Propuesta: el total de la línea, para que sumar la columna dé el total.

## Preguntas resueltas

- PS2 (Gaspar, 2026-12-13): el resumen semanal pasa a ser por producto y por sabor. Gaspar escribió "Agrega un si dice en la db para la consulta si es necesario"; se lee como "agregá un índice en la db para la consulta si es necesario" (lectura del coordinador, a confirmar con Gaspar) → T9.
- PS3 (Gaspar, 2026-12-13): una fila por ítem en el CSV de pedidos.
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T6 a T8) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. Diferencias con la propuesta: el resumen semanal y el CSV hoy no tienen productos, así que mostrarlos por sabor es una vista nueva (PS2, PS3); la descripción de la factura la arma el frontend.
- L2 (2026-12-13): Gaspar respondió PS2, PS3 y PS9. T4 y T5 ya no están frenadas; se suman S6, S7 y T9 (índice si hace falta). Quedan PS11 y PS12, con propuesta.
