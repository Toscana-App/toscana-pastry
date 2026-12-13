# US-SAB-04 — Carrito, stock y checkout por sabor

Objetivo: que el carrito muestre una línea por sabor con su precio, se borre por línea y controle stock sumando todas las líneas, y que al confirmar cada ítem del pedido guarde su sabor y su receta efectiva.
Branch: sugerida `feat/us-sab-04-carrito-checkout`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: backend, frontend. Esfuerzo: L. Prioridad: 4 (carril portal, después de 03).

## Historia

COMO cliente o negocio
QUIERO ver cada sabor como una línea en el carrito y el checkout
PARA revisar y corregir antes de pagar.

## Nombres

Código con `Variant` (`line_id`, `variant_id`, `variant_name`, `display_name`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, sección US-SAB-04.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/cart/router.py:77` `_build_cart`: chequea stock línea por línea, así que líneas que comparten insumo no se suman (ya falla hoy entre productos distintos).
  - `api/v1/cart/router.py:244` `DELETE /cart/items/{product_id}`; `CartItemOut` sin id de línea.
  - `api/v1/orders/router.py:381` `create_order_portal` (arma el pedido desde `body.items`), `_load_recipe_ingredients`, `_order_detail_schema`.
  - `api/v1/orders/schemas.py:90` `PortalOrderItemRequest`; #119 le agrega topes y `extra="forbid"`.
  - `domain/use_cases/order_stock_effects.py`: descuento y devolución desde el snapshot de cada ítem.
  - Frontend: keys de React con `product_id` en `CartPage.tsx:229` y `StepReview.tsx:205`; `components/checkout/OrderSummaryPanel.tsx`, `components/orders/MyOrdersPage.tsx`, `types/orders.ts`, `services/cartService.ts`, `lib/ga4-ecommerce.ts`, página pública de entrega (segmento `entrega` en `frontend/src/app/`).

## Specs

- S1. `CartItemOut`: `line_id`, `variant_id`, `variant_name`; `name` sigue siendo el del producto. Precio por línea con `with_variant` y la lista del rol.
- S2. `DELETE /cart/items/{line_id}` reemplaza el borrado por producto (404 si la línea es de otro usuario). Se cambia el contrato directamente; el frontend se actualiza en el mismo PR. `cartService.removeCartLine(lineId)`.
- S3. `_build_cart`: una sola carga de insumos con `ingredient_ids()`; stock calculado sumando el consumo de todas las líneas con `plan_order_deductions` sobre todos los snapshots juntos. Las líneas que no alcanzan quedan marcadas `out_of_stock`, en orden de `created_at`.
- S4. Líneas con sabor borrado o no disponible: se marcan `variant_not_available` y no se borran (recomendación PS10). El checkout las rechaza.
- S5. `create_order_portal`: los ítems llevan `variant_id`; para cada uno `resolve_variant` + `with_variant`; el snapshot guarda la receta efectiva, así `order_stock_effects.py` no cambia. `_load_recipe_ingredients` usa `ingredient_ids()`. `PortalOrderItemRequest` (con `extra="forbid"` de #119) suma `variant_id: str | None`; el hash de idempotencia cubre el body, así que incluye el sabor.
- S6. Salidas: `_order_detail_schema` y `OrderItemOut` con `variant_id`, `variant_name`, `display_name`. Mis pedidos, detalle de admin, página pública de entrega y GA4 `purchase` (`item_variant`) muestran el sabor.
- S7. Frontend: `CartPage`, `OrderSummaryPanel` y `StepReview` usan `line_id` como `key` y muestran "Budín mediano · Chocolate"; borrar llama con `line_id`; los botones +/- usan `setCartItemQty` (US-SAB-03) y fijan la cantidad de esa línea; `StepReview` manda `variant_id` solo en las líneas con sabor; una línea `variant_not_available` pide quitarla antes de confirmar.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (API) | `CartItemOut` con línea y sabor, precio por sabor (S1) | `api/v1/cart/router.py`, `schemas.py` | US-SAB-03 T1 | Integración: dos líneas del mismo producto con sabores distintos, cada una con su precio de lista por rol | pending |
| T2 | backend (API) | `DELETE /cart/items/{line_id}` (S2) | `api/v1/cart/router.py`, `sql_cart_repository.py` | T1 | Integración: borrar chocolate deja vainilla intacta; línea de otro usuario → 404 | pending |
| T3 | backend | Stock sumado entre líneas y líneas con sabor no disponible (S3, S4) | `api/v1/cart/router.py` (`_build_cart`), dominio si hace falta | T1 | Unit: suma de consumo de varias líneas. Integración: dos líneas que comparten insumo y juntas superan el stock → se marca la que no alcanza, por `created_at`; también entre productos distintos; sabor borrado → línea marcada `variant_not_available`, no borrada | pending |
| T4 | backend (API) | Pedido del portal con `variant_id` y receta efectiva (S5) | `api/v1/orders/router.py` (`create_order_portal`, `_load_recipe_ingredients`), `schemas.py` | US-SAB-06 T3, US-SAB-01 T3 | Integración: pedido con 2 chocolate y 1 vainilla guarda dos ítems con sabor y snapshot con extras, y descuenta stock; los 4 errores 422; carrito con línea `variant_not_available` no se confirma; reintento con la misma `Idempotency-Key` devuelve el mismo pedido; cancelar devuelve el stock de la receta efectiva; producto sin sabores igual que hoy | pending |
| T5 | backend (API) | Respuestas de pedido con sabor (S6) | `api/v1/orders/router.py` (`_order_detail_schema`), `schemas.py` (`OrderItemOut`) | T4 | Integración: detalle del portal y del admin con `variant_name` y `display_name`; pedido viejo igual que hoy | pending |
| T6 | e2e | Ciclo de compra con sabores | `backend/e2e/` | T4 | Agrega por batch, compra y ve el pedido con sabores | pending |
| T7 | frontend | Carrito y resumen por línea (S7) | `components/cart/CartPage.tsx`, `components/checkout/OrderSummaryPanel.tsx`, `types/orders.ts`, `services/cartService.ts` (+ tests) | T1, T2 (contrato) | RTL: "Budín mediano · Chocolate" con precio, cantidad y total; `key` = `line_id`; borrar llama `removeCartLine(lineId)`; +/- de chocolate fija esa línea y no toca vainilla; línea no disponible pide quitarla | pending |
| T8 | frontend | `StepReview` con `line_id` y `variant_id` (S7) | `components/checkout/StepReview.tsx` (+ test) | T4 (contrato) | RTL: `key` = `line_id`; el payload lleva `variant_id` solo en las líneas con sabor | pending |
| T9 | frontend | Mis pedidos, entrega pública y GA4 `purchase` con sabor (S6) | `components/orders/MyOrdersPage.tsx`, página de entrega, `lib/ga4-ecommerce.ts` (+ tests) | T5 | RTL: ítem con sabor lo muestra; pedido viejo sin sabor se ve igual; GA4 con `item_variant` | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Tests de los dos roles por sabor en carrito y pedido.
- [ ] Ningún precio calculado en el frontend.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-03 (y por ella de 02 y 06). Los campos de dominio y mappers de pedido ya vienen de US-SAB-06.
- Choca con #119 y #121 en `orders/schemas.py`, `orders/router.py` y la transacción: mergearlos antes. El tope y `extra="forbid"` de #119 se mantienen.
- El chequeo de stock sumado puede marcar sin stock carritos que hoy pasan: es lo correcto (hoy fallan al confirmar).

## Preguntas abiertas

- PS10 (Gaspar): una línea del carrito cuyo sabor se borró o se apagó. Recomendación de la arquitectura: dejarla marcada "No disponible" para que el cliente la vea y la quite, sin borrarla sola. Así está en T3 y T7.

## Preguntas resueltas

- PS1 (Gaspar, 2026-12-13): mismo producto y mismo sabor se suman en una línea; otro sabor es otra línea. Los +/- del carrito fijan la cantidad (confirmado por la arquitectura).
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T7 a T9) las toma frontend-developer; las de backend y e2e, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS1 y PS9.
- L3 (2026-12-13): alineado con la arquitectura: nombres `variant_*`, `removeCartLine`, keys por `line_id`, líneas `variant_not_available`, receta efectiva en el snapshot, entrega pública y detalle de admin con sabor. El `OrderItem` del portal con sabor pasó a US-SAB-06.
