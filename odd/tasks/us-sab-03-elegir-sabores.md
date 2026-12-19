# US-SAB-03 — Elegir sabores y cantidades

Objetivo: que el cliente o negocio elija una cantidad por sabor en el detalle de la tienda y las agregue al carrito con un solo botón, todo o nada. Mismo producto y mismo sabor suman; otro sabor es otra línea.
Branch: sugerida `feat/us-sab-03-elegir-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 3 (carril portal).

## Historia

COMO cliente o negocio
QUIERO elegir varios sabores y una cantidad para cada uno
PARA armar mi pedido en un solo paso.

## Nombres

Código con `Variant` (`variant_id`, códigos `variant_*`, `VariantQtyPicker`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, sección US-SAB-03.
- `security.md` §8: `CartItemCreate` hoy no tiene `extra="forbid"`.
- Código verificado en `main` (c6f2c36):
  - `backend/src/api/v1/cart/schemas.py:5` `CartItemCreate` (`product_id`, `qty` 1..999), sin `extra="forbid"`.
  - `backend/src/api/v1/cart/router.py:200` `add_cart_item`; `MAX_CART_LINES = 50` en `domain/cart.py:10`.
  - `frontend/src/components/cart/CartPage.tsx` `changeQty` usa `POST /cart/items` para fijar la cantidad (botones +/-).
  - `frontend/src/components/portal/ProductStoreDetail.tsx` agrega 1 con `addCartItem` de `services/cartService.ts`.

## Specs

- S1. `POST /cart/items/batch` con `CartBatchCreate(product_id, lines: list[{variant_id: str | None, qty: 1..999}])`, `extra="forbid"`, 1 a 10 líneas, sin `variant_id` repetido. Para cada línea: `resolve_variant` y `add_qty` (suma con tope 999). Si una falla no se guarda ninguna: un solo commit al final, rollback en error. Devuelve el carrito completo.
- S2. Agregar suma (PS1): si ya hay una línea del mismo producto y sabor, la cantidad se suma; otro sabor del mismo producto es otra línea.
- S3. `POST /cart/items` acepta `variant_id` opcional, con `extra="forbid"`, y sigue reemplazando la cantidad (lo usan los botones +/- del carrito).
- S4. `MAX_CART_LINES = 50` cuenta líneas, no productos (recomendación PS7). El batch valida el total antes de escribir.
- S5. Errores del portal con 422: `detail = {"code": "variant_not_available", "variant_id": "..."}` (también `variant_required`, `variant_not_allowed`, `variant_not_found`). Falta de stock sigue siendo `out_of_stock`.
- S6. Frontend: `VariantQtyPicker` en `ProductStoreDetail` (contador 0..999 por sabor; botón "Agregar N al carrito" deshabilitado con 0 y mientras la request está en curso) que llama al batch. `cartService`: `addCartItems(productId, lines)` y `setCartItemQty(productId, variantId, qty)`. Los 4 códigos van al mapa de mensajes y el error muestra el nombre del sabor. GA4 `add_to_cart` con un ítem por sabor e `item_variant` = nombre del sabor.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (API) | `POST /cart/items/batch` todo o nada que suma (S1, S2, S5) | `api/v1/cart/router.py`, `schemas.py`, `sql_cart_repository.py` si falta algo de 06 | US-SAB-06 T5, US-SAB-01 T3 | Integración: 3 chocolate con 2 ya en el carrito → 5; vainilla → línea nueva; suma que pasa 999 → 422 y nada guardado; un sabor no disponible y otro bien → 422 con el `variant_id` fallido y nada guardado; `variant_id` de otro producto → `variant_not_found`; producto con sabores sin `variant_id` → `variant_required`; sin sabores con `variant_id` → `variant_not_allowed`; `variant_id` repetido o 11 líneas → 422; campo extra → 422 | pending |
| T2 | backend (API) | `POST /cart/items` con `variant_id` y `extra="forbid"` (S3) | `api/v1/cart/router.py`, `schemas.py` | T1 | Integración: con y sin `variant_id` fija la cantidad de esa línea; campo extra → 422; producto sin sabores igual que hoy | pending |
| T3 | backend | Tope de 50 líneas (S4) | `domain/cart.py`, `api/v1/cart/router.py` | T1 | Integración: carrito con 49 líneas y batch de 2 sabores nuevos → 422 y nada guardado | pending |
| T4 | e2e | Agregar dos sabores y volver a agregar uno | `backend/e2e/` | T1 | El cliente ve la suma en el carrito | pending |
| T5 | frontend | `cartService` y tipos con batch y cantidad por línea (S6) | `frontend/src/services/cartService.ts`, `types/orders.ts` (+ test) | T1, T2 (contrato) | Vitest: `addCartItems` arma el body del batch sin campos de más; `setCartItemQty` manda `variant_id` | pending |
| T6 | frontend | `VariantQtyPicker` en el detalle de tienda y mensajes de error (S6) | `components/portal/VariantQtyPicker.tsx` (nuevo), `ProductStoreDetail.tsx` (+ tests) | T5, US-SAB-02 T8 | RTL: con 0 el botón está deshabilitado; 2 + 3 dice "Agregar 5 al carrito"; deshabilitado mientras carga; error de un sabor muestra su nombre; contador usable con teclado | pending |
| T7 | frontend | GA4 `add_to_cart` con `item_variant` | `lib/ga4-ecommerce.ts` (+ test) | T6 | Vitest: un ítem por sabor con `item_variant` | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Ningún subtotal calculado en el frontend.
- [ ] `extra="forbid"` en todos los cuerpos nuevos o tocados.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-02 (detalle con sabores) y US-SAB-06 (repositorio de carrito por línea).
- Va antes de US-SAB-04. Riesgo: hasta que entre 04, el carrito muestra dos líneas del mismo producto con la misma `key` de React. Mergear 03 y 04 seguidos, o mover el cambio de `key` a `line_id` a este PR si 04 se atrasa.

## Preguntas abiertas

- PS7 (Gaspar): tope del carrito. Recomendación de la arquitectura: 50 líneas, igual que el tope de ítems por pedido de #119. Así está en T3.

## Preguntas resueltas

- PS1 (Gaspar, 2026-12-13): mismo producto y mismo sabor se suman en una línea; mismo producto con otro sabor queda como otra línea. La arquitectura confirma que el batch suma y que los botones +/- del carrito reemplazan.
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T5 a T7) las toma frontend-developer; las de backend y e2e, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS1 y PS9.
- L3 (2026-12-13): alineado con la arquitectura: nombres `variant_*`, batch de 1 a 10 líneas con `add_qty`, error con `code` y `variant_id`, `VariantQtyPicker`, `addCartItems`/`setCartItemQty`, tope de 50 líneas y e2e. La validación de sabor (`resolve_variant`) quedó en US-SAB-01 y el repositorio por línea en US-SAB-06.
