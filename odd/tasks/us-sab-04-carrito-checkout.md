# US-SAB-04 — Carrito y checkout por sabor

Objetivo: que cada sabor sea una línea del carrito y del checkout, que el chequeo de stock sume el consumo de todas las líneas y que el pedido del portal guarde el sabor de cada ítem.
Branch: sugerida `feat/us-sab-04-carrito-checkout`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`.
Capas: backend, frontend. Esfuerzo: L. Prioridad: 5 (carril portal).

## Historia

COMO cliente o negocio
QUIERO ver cada sabor como una línea en el carrito y el checkout
PARA revisar y corregir antes de pagar.

## Fuente de verdad

- Propuesta, Cambios de API (Carrito, Pedidos), Impacto (Chequeo del carrito), Cambios de frontend (Carrito y checkout, Mis pedidos) y US-SAB-04.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/cart/router.py:77` `_build_cart`: chequea stock línea por línea (`plan_order_deductions({product.id: snapshot})`), así que tres líneas que comparten harina no se suman. Ya falla hoy entre productos que comparten insumos.
  - `api/v1/cart/router.py:244` `DELETE /cart/items/{product_id}` borra por producto; `CartItemOut` no tiene id de línea.
  - `api/v1/orders/router.py:381` `create_order_portal`: el pedido se arma desde `body.items` (no desde el carrito) y ahí sí suma el consumo de todas las líneas.
  - `api/v1/orders/schemas.py:90` `PortalOrderItemRequest` (`product_id`, `quantity`, `portion_note`) sin `extra="forbid"`; el PR #119 (US-SEC-06) le agrega topes y `extra="forbid"`.
  - `domain/order.py:40` `OrderItem` del portal (distinto de `domain/orders.py:94`, el del admin).
  - Frontend: `components/cart/CartPage.tsx`, `components/checkout/StepReview.tsx`, `components/checkout/OrderSummaryPanel.tsx`, `components/orders/MyOrdersPage.tsx`, `types/orders.ts`, `services/cartService.ts`, `services/ordersService.ts`.

## Specs

- S1. `CartItemOut` suma `line_id`, `flavor_id` y `flavor_name`. `DELETE /cart/items/{line_id}` reemplaza el borrado por producto.
- S2. `_build_cart` suma el consumo de todas las líneas antes de comparar con el stock; las líneas que no alcanzan quedan marcadas sin stock.
- S3. `PortalOrderItemRequest` acepta `flavor_id`; el pedido guarda `flavor_id` y `flavor_name`, precio y snapshot salen de la receta del sabor; las respuestas devuelven `flavor_name`. Mismos errores 422 que US-SAB-03.
- S4. Frontend: una línea por sabor ("Budín mediano · Chocolate") con precio unitario, cantidad y total; borrar una línea no toca los otros sabores; editar la cantidad de una línea fija la cantidad de ese sabor, sin sumar (US-SAB-03 S5); `StepReview` manda `flavor_id` por ítem; Mis pedidos muestra el sabor; GA4 con `item_variant`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (API) | `CartItemOut` con línea y sabor; precio por sabor (S1) | `api/v1/cart/schemas.py`, `api/v1/cart/router.py` | US-SAB-03 T2 | Integración: dos líneas del mismo producto con sabores distintos, cada una con su precio de lista por rol | pending |
| T2 | backend (API) | `DELETE /cart/items/{line_id}` (S1) | `api/v1/cart/router.py`, `sql_cart_repository.py` | T1 | Integración: borrar chocolate deja arándano intacto; id de otro usuario → 404 | pending |
| T3 | backend | Stock del carrito sumado entre líneas (S2) | `api/v1/cart/router.py` (`_build_cart`), dominio si hace falta | T1 | Integración: harina para 4 budines y carrito con 2 chocolate + 3 arándano → las líneas quedan marcadas sin stock; también entre productos distintos que comparten insumo | pending |
| T4 | backend (dominio) | `OrderItem` del portal con sabor | `domain/order.py` | US-SAB-01 T3 | Unit: ítem con sabor guarda id y nombre; sin sabor igual que hoy | pending |
| T5 | backend (API) | Pedido del portal con `flavor_id` (S3) | `api/v1/orders/schemas.py`, `api/v1/orders/router.py` (`create_order_portal`, `_order_detail_schema`) | T4, US-SAB-06 T3 | Integración: pedido con 2 chocolate y 1 arándano guarda dos ítems con sabor y snapshot de la receta del sabor; los 4 errores 422; reintento con la misma `Idempotency-Key` devuelve el mismo pedido con sabores; producto sin sabores igual que hoy | pending |
| T6 | e2e | Ciclo de compra con sabores | `backend/e2e/` | T5 | El e2e agrega por batch, compra y ve el pedido con sabores | pending |
| T7 | frontend | Carrito y resumen con una línea por sabor, borrado por línea y edición de cantidad por línea (S4) | `components/cart/CartPage.tsx`, `components/checkout/OrderSummaryPanel.tsx`, `types/orders.ts`, `services/cartService.ts` (+ tests) | T1, T2 (contrato) | RTL: "Budín mediano · Chocolate" con precio, cantidad y total; borrar una línea llama con su `line_id`; cambiar la cantidad de chocolate fija esa línea (`POST /cart/items` con su `flavor_id`) y no toca arándano | pending |
| T8 | frontend | `StepReview` manda `flavor_id` por ítem (S4) | `components/checkout/StepReview.tsx` (+ test) | T5 (contrato) | RTL: el payload lleva `flavor_id` solo en las líneas con sabor | pending |
| T9 | frontend | Mis pedidos muestra el sabor; GA4 `purchase` con `item_variant` | `components/orders/MyOrdersPage.tsx`, `lib/ga4-ecommerce.ts` (+ tests) | T5 | RTL: ítem con sabor lo muestra; pedido viejo sin sabor se ve igual | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Tests de los dos roles por sabor en carrito y pedido.
- [ ] Ningún precio calculado en el frontend.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-03 y US-SAB-06.
- `api/v1/orders/schemas.py` y `orders/router.py` los tocan los PRs #119 (US-SEC-06), #121 (US-SEC-05), #115, #120 y #123. Empezar después de esos merges o rebasear; el tope de 50 ítems y `extra="forbid"` de #119 se mantienen.

## Preguntas abiertas

- PS7 (Gaspar): ¿el tope de 50 líneas del carrito sigue igual con una línea por sabor?
- PS10 (Gaspar): una línea del carrito cuyo sabor se borró, ¿se elimina sola o queda marcada "No disponible"?

## Preguntas resueltas

- PS1 (Gaspar, 2026-12-13): mismo producto y mismo sabor se suman en una línea; otro sabor es otra línea. Ya no frena esta historia.
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T7 a T9) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. El arreglo del stock sumado (T3) también corrige un caso que ya falla hoy entre productos que comparten insumos.
- L2 (2026-12-13): Gaspar respondió PS1 y PS9. T7 suma la edición de cantidad por línea.
