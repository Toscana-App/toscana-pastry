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
- S4. Resumen semanal agrupado por producto y sabor (alcance a definir en PS2).
- S5. Confirmar descuenta base más extras; cancelar reintegra lo mismo.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | `OrderItem` del admin con sabor | `domain/orders.py` | US-SAB-01 T3 | Unit: ítem con sabor; sin sabor igual que hoy | pending |
| T2 | backend (API) | Alta, edición y preview con `flavor_id` (S1, S2) | `api/v1/orders/schemas.py`, `api/v1/orders/router.py` (`_price_items`, `create_order`, `preview_order`, `update_order`, `_detail_response`) | T1, US-SAB-06 T3 | Integración: pedido de 2 chocolate guarda sabor y snapshot con cacao; editar la receta del sabor después no cambia el pedido; los 4 errores 422 | pending |
| T3 | backend | Stock con receta del sabor (S5) | `domain/use_cases/order_stock_effects.py` (test), router de estado | T2 | Integración: confirmar 2 chocolate baja cacao y base por 2 budines; cancelar devuelve lo mismo | pending |
| T4 | backend | WhatsApp y CSV con sabor (S3) | `api/v1/orders/router.py` (`_whatsapp_message`, `_orders_csv_rows`) | T2, PS3 | Integración: el mensaje dice "2 x Budín mediano · Chocolate"; CSV según PS3, con `csv_safe` en el nombre | pending |
| T5 | backend | Resumen semanal por producto y sabor (S4), en JSON y PDF | `api/v1/orders/router.py` (`weekly_summary`, `weekly_summary_pdf`), `pdfgenerator/` si cambia la plantilla | T2, PS2 | Integración: 2 chocolate y 1 arándano en la semana → dos filas separadas | pending (frenada por PS2) |
| T6 | frontend | Tipos, esquema y service de pedidos con sabor | `modules/orders/types.ts`, `schema.ts`, `service.ts` (+ tests) | T2 (contrato) | Vitest: el esquema acepta `flavor_id` y lo exige cuando el producto tiene sabores | pending |
| T7 | frontend | Selector de sabor por línea en alta y edición | `modules/orders/components/OrderWizard.tsx`, `OrderDetailPage.tsx` (+ tests) | T6 | RTL: producto con sabores pide elegir sabor; dos líneas del mismo producto con sabores distintos; producto sin sabores igual que hoy | pending |
| T8 | frontend | Sabor en detalle, resumen semanal y factura (S3, S4) | `OrderDetailPage.tsx`, `WeeklySummaryView.tsx`, `modules/invoicing/components/InvoiceDialog.tsx` (+ tests) | T5, T6 | RTL: el detalle y la descripción precargada de la factura dicen "Budín mediano · Chocolate" | pending |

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

- PS2 (Gaspar, frena T5): el resumen semanal hoy lista pedidos, no productos. "Agrupa por producto y sabor" es una vista de producción nueva. ¿Se agrega como una tabla más (producto · sabor · unidades) en la vista y el PDF, o reemplaza la lista de pedidos?
- PS3 (Gaspar, frena T4): el CSV de pedidos tiene una fila por pedido. ¿Pasa a una fila por ítem, o se agrega una columna con el detalle "2 x Budín · Chocolate"?
- PS9 (Gaspar): T6 a T8 son de frontend. ¿Las toma frontend-developer?

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. Diferencias con la propuesta: el resumen semanal y el CSV hoy no tienen productos, así que mostrarlos por sabor es una vista nueva (PS2, PS3); la descripción de la factura la arma el frontend.
