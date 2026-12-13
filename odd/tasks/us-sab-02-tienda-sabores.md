# US-SAB-02 — Ver sabores en la tienda

Objetivo: que el detalle de un producto en la tienda liste sus sabores con el precio de la lista del rol y marque los que no tienen stock, y que el catálogo muestre la cantidad de sabores y el precio "desde".
Branch: sugerida `feat/us-sab-02-tienda-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, e2e de fuga de roles en `frontend/e2e/`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 3 (carril portal).

## Historia

COMO cliente o negocio
QUIERO ver en el detalle del producto los sabores con su precio
PARA saber qué puedo pedir.

## Fuente de verdad

- Propuesta, Cambios de API (Tienda, detalle y listado), Cambios de frontend (Detalle de tienda y Catálogo) y US-SAB-02.
- `AGENTS.md`: nunca devolver precios de `cliente` a `negocio` ni al revés; probar los dos roles.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/products/router.py:406` `get_product` con `audience`: devuelve `price` único y oculta (404) un producto no disponible o sin precio completo. No calcula stock.
  - `api/v1/products/router.py:152` `_build_store_rows`: listado de tienda con precio por audiencia.
  - `domain/order_pricing.py:119,142` `plan_order_deductions` y `check_stock`, reutilizables para saber si un sabor tiene stock para 1 unidad.
  - Frontend: `frontend/src/components/portal/ProductStoreDetail.tsx`, `components/catalog/ProductsCatalog.tsx`, `services/storeService.ts`, `types/pricing.ts` (`StoreProductDetail`), `lib/ga4-ecommerce.ts`.

## Specs

- S1. `GET /products/{id}?audience=` suma `flavors: [{id, name, price, available}]` en orden, sin sabores apagados ni borrados; `price` de cada sabor según la lista del rol; `available: false` si algún insumo de base más extras no alcanza para 1 unidad.
- S2. `price` del producto pasa a ser el menor de sus sabores. Producto sin sabores: `flavors: []` y todo igual que hoy.
- S3. Listado de tienda: cada producto suma `flavor_count` y su precio es el menor ("desde").
- S4. Frontend: el detalle lista sabores con precio; los sin stock deshabilitados con "Sin stock". La tarjeta del catálogo muestra "3 sabores" y "desde $X".

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | Disponibilidad de un sabor por stock (S1) | `domain/order_pricing.py` o módulo nuevo en `domain/` | US-SAB-01 T3 | Unit: sabor con un insumo en cero → no disponible; base con stock y extra sin stock → no disponible | pending |
| T2 | backend (API) | Detalle de tienda con `flavors` (S1, S2) | `api/v1/products/router.py` (`get_product`) | T1, US-SAB-01 T4 | Integración: el mismo producto pedido como `negocio` y como `cliente` devuelve solo los precios de su lista, también por sabor; sabor apagado no aparece; sin sabores → `flavors: []` y el resto igual | pending |
| T3 | backend (API) | Listado de tienda con `flavor_count` y precio "desde" (S3) | `api/v1/products/router.py` (`_build_store_rows`, `list_products`) | T2, PS4 | Integración: producto con sabores de $1.000 y $1.200 → `price` 1000 y `flavor_count` 2, para los dos roles | pending |
| T4 | e2e | Fuga de listas por sabor | `frontend/e2e/` (chequeo de fuga de roles) | T2, T3 | El chequeo cubre el precio de cada sabor en detalle y listado | pending |
| T5 | frontend | Tipos y service de tienda con sabores | `types/pricing.ts`, `services/storeService.ts` (+ test) | T2 (contrato) | Vitest: parsea `flavors` y `flavor_count`; sin sabores sigue igual | pending |
| T6 | frontend | Lista de sabores en el detalle, con "Sin stock" (S4) | `components/portal/ProductStoreDetail.tsx` (+ test) | T5 | RTL: 3 sabores con su precio; el sin stock deshabilitado y con "Sin stock"; producto sin sabores igual que hoy | pending |
| T7 | frontend | Tarjeta del catálogo con "N sabores" y "desde $X" (S4) | `components/catalog/ProductsCatalog.tsx` (+ test) | T5 | RTL: `flavor_count` 3 muestra "3 sabores" y "desde"; 0 no muestra nada nuevo | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Tests de los dos roles por sabor (una fuga entre listas es falla crítica).
- [ ] El frontend no calcula ningún precio.
- [ ] Accesibilidad del estado "Sin stock" (no solo color).
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 (T3, T4). No necesita US-SAB-06.
- Puede ir en paralelo con US-SAB-05 y US-SAB-07.
- Comparte `api/v1/products/router.py` con #115, #119 y #120.

## Preguntas abiertas

- PS4 (Gaspar): un producto con sabores donde todos están apagados o sin stock, ¿se oculta del catálogo o se ve con todos deshabilitados?
- PS6 (Gaspar): hoy el detalle de tienda no calcula stock para ningún producto. ¿"Sin stock" se muestra solo en sabores o también en productos sin sabores?
- PS8 (Gaspar): la lista de precios en CSV y PDF (`GET /products/pricelist/csv` y `/pdf`) no está en la propuesta. ¿Lista una fila por sabor o queda como hoy?

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T5 a T7) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master. Diferencia con la propuesta: el cálculo de stock en el detalle es nuevo (hoy solo el carrito y el pedido lo chequean).
- L2 (2026-12-13): Gaspar respondió PS9: frontend-developer toma las tareas de frontend.
