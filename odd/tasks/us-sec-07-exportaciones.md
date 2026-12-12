# US-SEC-07 — Exportaciones y exposición mínima

Objetivo: que los CSV exportados no ejecuten fórmulas al abrirse en Excel y que categorías y tags no cuenten productos no publicados para quien no es admin.
Branch: sugerida `fix/us-sec-07-exportaciones`. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend y, si se toca, `pdfgenerator/`).
Capas: backend (api + domain + data) y pdfgenerator (opcional). Esfuerzo: S.

## Historia

COMO admin de Pastelería Toscana
QUIERO que los CSV de productos, precios, órdenes y presupuestos se abran sin ejecutar fórmulas
PARA que un dato cargado con `=`, `+`, `-` o `@` no corra código en mi Excel.

## Fuente de verdad

- Diseño: G7 y US-SEC-07 (#7, #13, #21, #29 opcional).
- Doble check: "A ajustar": hay **tres** copias de la neutralización, no dos, y el cambio de `category_counts`/`tag_counts` es un cambio de firma del puerto.
- Código verificado en `main`:
  - `api/v1/products/router.py:92` `_FORMULA_PREFIXES` (sin `\r`) y `:123` `_csv_safe`.
  - `api/v1/calc/router.py:1283` `_csv_safe` propio (ya incluye `\r`).
  - `api/v1/orders/router.py:985-1000` `_orders_csv_rows` sin neutralizar; `api/v1/budgets/router.py:255-271` CSV de presupuestos sin neutralizar.
  - `api/v1/products/router.py:380-402`: `/categories` y `/tags` con `require_admin_or_audience` llaman `category_counts()`/`tag_counts()` sin filtro de publicados.
  - `pdfgenerator/src/pdfgenerator/renderers/budget.py:133`: `req.seq` sin `escape()` (falso positivo #29: `seq` lo genera el servidor).

## Specs

- S1. Un módulo compartido (por ejemplo `api/v1/csv_export.py`) con la neutralización y los prefijos `=`, `+`, `-`, `@`, `\t`, `\r`. Reemplaza las tres copias.
- S2. Se aplica a columnas de texto de los CSV de productos, lista de precios (calc), órdenes y presupuestos. No a columnas numéricas (montos negativos).
- S3. `category_counts`/`tag_counts` reciben `published_only`; `True` para quien no es admin.
- S4. (Opcional, P13) `escape(str(req.seq))` en el PDF de presupuesto.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Módulo compartido (S1) | `api/v1/csv_export.py` (nuevo), `tests/unit/api/` | — | Unit: cada prefijo se neutraliza; texto normal y números quedan iguales | pending |
| T2 | backend | Productos y calc usan el módulo; se borran las copias locales | `api/v1/products/router.py`, `api/v1/calc/router.py` | T1 | Tests de export existentes verdes; sin `_csv_safe` local | pending |
| T3 | backend | CSV de órdenes neutralizado (S2) | `api/v1/orders/router.py` | T1 | Integración: cliente `=HYPERLINK(...)` sale con apóstrofo; total negativo no cambia | pending |
| T4 | backend | CSV de presupuestos neutralizado (S2) | `api/v1/budgets/router.py` | T1 | Integración: igual que T3 | pending |
| T5 | domain + data + api | `published_only` en el puerto, la implementación, los fakes y el router (S3) | puerto en `domain/`, `data/repositories/sql_product_repository.py`, fakes de test, `api/v1/products/router.py` | — | Integración por rol: un producto no publicado cuenta para admin y no para `negocio`/`cliente` | pending |
| T6 | pdfgenerator | `escape(str(req.seq))` (S4) | `pdfgenerator/src/pdfgenerator/renderers/budget.py` | P13 | Test del render con `seq` normal sin cambios | optional |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` verde (y la suite de `pdfgenerator/` si se hace T6).
- [ ] Una sola implementación de la neutralización en el repo.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Sin US previa.
- Comparte `orders/router.py` y `products/router.py` con US-SEC-05 y US-SEC-06: mergear en orden y rebasear.
- Caso borde aceptado por el diseño: teléfonos `+549...` quedan con apóstrofo inicial (Excel lo oculta y lo trata como texto).

## Preguntas abiertas

- P13: ¿incluimos el escape de `seq` (#29, falso positivo, una línea) o lo dejamos afuera?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño y el doble check.
