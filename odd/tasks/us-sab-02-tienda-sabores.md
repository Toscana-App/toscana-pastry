# US-SAB-02 — Sabores en la tienda y en la lista de precios

Objetivo: que el detalle de un producto en la tienda liste sus sabores con el precio de la lista del rol y marque los que no tienen stock, que el catálogo muestre el precio "desde", y que la lista de precios tenga una fila por sabor.
Branch: sugerida `feat/us-sab-02-tienda-sabores`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src`, `frontend/e2e/roles-no-leak.mjs`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 2 (después de 01, en paralelo con US-SAB-06).

## Historia

COMO cliente o negocio
QUIERO ver en el detalle del producto los sabores con su precio
PARA saber qué puedo pedir.

## Nombres

Código con `Variant` (`variants`, `variant_count`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, sección US-SAB-02.
- `AGENTS.md`: nunca devolver precios de `cliente` a `negocio` ni al revés; probar los dos roles.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/products/router.py:406` `get_product` con `audience`: precio único, oculta (404) un producto sin precio completo. No calcula stock.
  - `api/v1/products/router.py:152` `_build_store_rows`: listado con precio por audiencia.
  - `api/v1/products/router.py:604,638` lista de precios CSV y PDF.
  - `domain/order_pricing.py:119` `plan_order_deductions`, reutilizable para saber si un sabor alcanza para 1 unidad.
  - Frontend: `frontend/src/types/pricing.ts`, `ProductCard.tsx`, `components/portal/ProductStoreDetail.tsx` (agrega 1 con `addCartItem`), `frontend/e2e/roles-no-leak.mjs`.

## Specs

- S1. `_build_store_rows`: para productos con sabores, precio por audiencia de cada sabor disponible con `with_variant` + `derive_audience_price`. Un sabor con precio incompleto no se muestra. Si no queda ningún sabor con precio, el producto se oculta.
- S2. Listado de tienda: `price` = mínimo de los sabores disponibles (la tarjeta lo muestra como "desde") y `variant_count`. Sin sabores, `price` como hoy y `variant_count: 0`.
- S3. Disponibilidad por stock, solo en el detalle: un sabor está disponible si está activo y su receta efectiva alcanza para 1 unidad (`plan_order_deductions` sobre `with_variant`). El listado no calcula stock.
- S4. Detalle de tienda: `variants[{id, name, price, available}]` ordenados por `position`. Nunca se exponen extras, costos ni la otra lista de precios.
- S5. Lista de precios CSV y PDF: una fila por sabor con el formato "Producto · Sabor"; producto sin sabores, una fila como hoy. Mantener `csv_safe` de #115.
- S6. Frontend: `ProductCard` muestra "desde $X" si `variant_count > 0`. `ProductStoreDetail` lista los sabores con su precio; los no disponibles se ven deshabilitados con "Sin stock". Si el producto tiene sabores, el botón Agregar queda deshabilitado hasta US-SAB-03, para no mandar al carrito una línea sin sabor.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Precio por sabor y precio mínimo en la tienda (S1, S2) | `api/v1/products/router.py` (`_build_store_rows`, `list_products`), `schemas.py` | US-SAB-01 T3 y T7 | Unit: cálculo del mínimo. Integración: sabores de $1.000 y $1.200 → `price` 1000 y `variant_count` 2, para los dos roles; sabor con insumo sin precio no aparece; sin ningún sabor con precio → producto oculto; sin sabores, respuesta de hoy más `variant_count: 0` | pending |
| T2 | backend | Disponibilidad por stock en el detalle (S3) | `api/v1/products/router.py` (`get_product`) | T1 | Integración: sabor con un extra sin stock → `available: false`; base sin stock → todos `false` | pending |
| T3 | backend | Detalle de tienda con `variants` por rol (S4) | `api/v1/products/router.py`, `schemas.py` | T2 | Integración: `negocio` y `cliente` ven solo su lista, también por sabor; la respuesta no trae extras ni costos; sabor apagado o borrado no aparece | pending |
| T4 | backend | Lista de precios con una fila por sabor (S5) | `api/v1/products/router.py` (pricelist CSV y PDF), `data/pdf/client.py` si cambia la forma de las filas | T1 | Integración: CSV con una fila por sabor "Budín mediano · Chocolate" y su precio; textos con `csv_safe`; producto sin sabores igual que hoy | pending |
| T5 | e2e | Fuga de listas con sabores | `frontend/e2e/roles-no-leak.mjs` | T3 | El chequeo cubre un producto con sabores para `negocio` y `cliente` | pending |
| T6 | frontend | Tipos de tienda con `variants` y `variant_count` | `frontend/src/types/pricing.ts` (+ test) | T3 (contrato) | `tsc` verde; sin sabores sigue igual | pending |
| T7 | frontend | "desde $X" en la tarjeta (S6) | `ProductCard.tsx` (+ test) | T6 | RTL: `variant_count` > 0 muestra "desde"; 0 no muestra nada nuevo | pending |
| T8 | frontend | Lista de sabores con "Sin stock" y Agregar deshabilitado (S6) | `components/portal/ProductStoreDetail.tsx` (+ test) | T6 | RTL: 3 sabores con su precio; el no disponible deshabilitado y con "Sin stock" (no solo color); con sabores el botón Agregar está deshabilitado; sin sabores igual que hoy | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `npm test`, `npx tsc --noEmit`, `npx eslint src` y `roles-no-leak.mjs` verdes.
- [ ] Tests de los dos roles por sabor (una fuga entre listas es falla crítica).
- [ ] El frontend no calcula ningún precio.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende solo de US-SAB-01. Va en paralelo con US-SAB-06.
- La fila "Producto · Sabor" de la lista de precios usa el mismo formato que `display_name` de US-SAB-06. Como 02 y 06 van en paralelo, quien entre segundo reutiliza el formato del primero para no tener dos.
- Comparte `api/v1/products/router.py` con #115, #119 y #120: mergearlos antes.

## Preguntas abiertas

Las tres están diseñadas con la recomendación de la arquitectura. Si Gaspar elige otra cosa, cambian las tareas indicadas.

- PS4 (Gaspar): producto con todos los sabores no disponibles. Recomendación: mostrarlo con "Sin stock" y sin poder agregar; ocultarlo solo si ningún sabor tiene precio completo (T1, T8).
- PS6 (Gaspar): "Sin stock" en la tienda. Recomendación: solo por sabor y solo en el detalle; el listado no calcula stock (T2).
- PS8 (Gaspar): lista de precios. Recomendación: una fila por sabor; la arquitectura dice que no es opcional, porque el precio base no se vende (T4).

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T6 a T8) las toma frontend-developer; las de backend y e2e, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS9.
- L3 (2026-12-13): alineado con la arquitectura: nombres `variants`/`variant_count`, precio mínimo en el listado, disponibilidad solo en el detalle, lista de precios por sabor (entra en esta historia), botón Agregar deshabilitado hasta 03, e2e `roles-no-leak.mjs`. Ahora depende solo de 01 y corre en paralelo con 06.
