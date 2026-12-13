# US-SAB-03 — Elegir sabores y cantidades

Objetivo: que el cliente o negocio elija varios sabores con una cantidad para cada uno y los agregue al carrito en un solo paso, todo o nada.
Branch: sugerida `feat/us-sab-03-elegir-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `npm test`, `npx tsc --noEmit`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 4 (carril portal).

## Historia

COMO cliente o negocio
QUIERO elegir varios sabores y una cantidad para cada uno
PARA armar mi pedido en un solo paso.

## Fuente de verdad

- Propuesta, Cambios de API (Carrito, Errores 422), Cambios de frontend (Detalle de tienda) y US-SAB-03. Decisión D3 (sin cantidad mínima).
- `security.md` §8 y la propuesta, Impacto: `CartItemCreate` hoy no tiene `extra="forbid"`.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/cart/schemas.py:5` `CartItemCreate` (`product_id`, `qty` 1..999), sin `extra="forbid"`.
  - `api/v1/cart/router.py:200` `add_cart_item`; `MAX_CART_LINES = 50` en `domain/cart.py:10`.
  - `data/repositories/sql_cart_repository.py` `upsert_item`: **reemplaza** la cantidad (`row.qty = qty`), no la suma.
  - Frontend: `components/portal/ProductStoreDetail.tsx` agrega siempre 1 unidad con `addCartItem` de `services/cartService.ts`.

## Specs

- S1. `POST /cart/items` acepta `flavor_id`; `extra="forbid"`.
- S2. Nuevo `POST /cart/items/batch` con `{product_id, lines: [{flavor_id, qty}]}`; valida todas las líneas antes de escribir y agrega todo o nada. Agregar **suma**: si ya hay una línea del mismo producto y el mismo sabor, la cantidad se suma a esa línea; un sabor distinto del mismo producto queda como otra línea (PS1). La suma respeta el tope de 999 por línea.
- S5. `POST /cart/items` sigue fijando la cantidad exacta de la línea (producto, sabor): es lo que usa hoy el carrito para editar la cantidad (`CartPage.tsx` `changeQty`).
- S3. Errores 422: `flavor_required` (producto con sabores sin `flavor_id`), `flavor_not_allowed` (producto sin sabores con `flavor_id`), `flavor_not_found` (sabor de otro producto o borrado), `flavor_not_available` (apagado o sin stock). La respuesta dice qué sabor falló.
- S4. Frontend: contador 0..999 por sabor; el botón dice "Agregar N al carrito" con el total de unidades y se deshabilita con 0; llama al batch; si falla un sabor, no se agrega ninguno y se muestra cuál.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | Validación de sabor por línea (S3) | `domain/cart.py` o módulo nuevo en `domain/` | US-SAB-01 T2 | Unit: los cuatro códigos de error, cada uno con su caso | pending |
| T2 | backend (API) | `flavor_id` y `extra="forbid"` en `POST /cart/items` (S1) | `api/v1/cart/schemas.py`, `api/v1/cart/router.py` | T1, US-SAB-06 T2 | Integración: producto con sabores sin `flavor_id` → 422 `flavor_required`; campo extra → 422; producto sin sabores sin `flavor_id` → igual que hoy | pending |
| T3 | backend (API) | `POST /cart/items/batch` todo o nada (S2, S3) | `api/v1/cart/schemas.py`, `api/v1/cart/router.py`, `sql_cart_repository.py` | T2 | Integración: 2 chocolate + 3 arándano → dos líneas 2 y 3; volver a agregar 1 chocolate → chocolate 3 y arándano 3 (suma en la misma línea); agregar otro sabor del mismo producto → línea nueva; suma que pasa 999 → 422 y el carrito no cambia; una línea con `flavor_id` de otro producto → 422 `flavor_not_found` y el carrito no cambia; tope de líneas respetado | pending |
| T4 | frontend | Service de carrito con `flavor_id` y batch | `services/cartService.ts` (o `modules/` según la regla de servicios nuevos) (+ test) | T3 (contrato) | Vitest: arma el body del batch sin campos de más | pending |
| T5 | frontend | Selector de sabores con contadores y botón "Agregar N al carrito" (S4) | `components/portal/ProductStoreDetail.tsx` (+ test) | T4, US-SAB-02 T6 | RTL: con 0 el botón está deshabilitado; 2 + 3 dice "Agregar 5 al carrito"; error de un sabor muestra su nombre y no cambia el carrito; contador usable con teclado | pending |
| T6 | frontend | GA4 `add_to_cart` con `item_variant` = nombre del sabor | `lib/ga4-ecommerce.ts`, `ProductStoreDetail.tsx` (+ test) | T5 | Vitest: un ítem por sabor con `item_variant` | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Ningún subtotal calculado en el frontend (se muestra el precio unitario y el total sale del carrito).
- [ ] `extra="forbid"` en todos los cuerpos nuevos o tocados.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-02 (detalle con sabores) y US-SAB-06 T2 (carrito por línea).
- Va antes de US-SAB-04.

## Preguntas abiertas

- PS7 (Gaspar): con sabores cada sabor es una línea. ¿El tope de 50 líneas del carrito sigue igual?

## Preguntas resueltas

- PS1 (Gaspar, 2026-12-13): mismo producto y mismo sabor se suman en una línea; mismo producto con otro sabor queda como otra línea. Lectura del Scrum Master: aplica a agregar desde la tienda (batch); editar la cantidad en el carrito sigue fijando el número, como hoy (S5).
- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T4 a T6) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. Diferencia con la propuesta: el caso "volver a agregar suma" contradice el comportamiento actual de `upsert_item`; queda como PS1.
- L2 (2026-12-13): Gaspar respondió PS1 y PS9. T3 ya no está frenada; S2, S5 y el criterio de T3 actualizados.
