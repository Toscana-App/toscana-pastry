# US-SAB-07 — Presupuestos con sabor

Objetivo: que cada ítem de un presupuesto pueda llevar sabor, con su costo y precio, que el PDF, el WhatsApp y el exporte lo muestren, y que al convertir a pedido el sabor pase al pedido.
Branch: sugerida `feat/us-sab-07-presupuestos`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 4 (carril admin, después de 05).

## Historia

COMO dueña
QUIERO elegir el sabor y la cantidad de cada línea del presupuesto
PARA mandarle al cliente un presupuesto exacto y convertirlo en pedido sin volver a cargarlo.

## Nombres

Código con `Variant` (`variant_id`, `VariantSelect`); en pantalla "sabor". Ver US-SAB-01.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/YLREJ53Zg2Mdk7jpGEjcbr, sección US-SAB-07.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/budgets/schemas.py:11` `BudgetItemInput` (`product_id`, `qty`, `price_override`), `extra="forbid"`.
  - `domain/use_cases/derive_budget_items.py`: `BudgetItemDraft` y una tupla interna `raw`; cotiza con `unit_product_cost`.
  - `domain/use_cases/convert_budget_to_order.py` (o `create_full_from_budget` si #121 ya está en `main`).
  - `api/v1/budgets/router.py`: `create_budget`, `update_budget`, `patch_budget_items`, `recalculate_budget`, `convert_to_order`, `budget_whatsapp_link`, `export_budgets`.
  - `budget_items` no tiene unicidad por producto: dos sabores del mismo producto no necesitan migración.
  - Frontend: `modules/budgets/components/BudgetWizard.tsx`, `BudgetEditPage.tsx`, `BudgetDetailPage.tsx`, `modules/budgets/types.ts`, `schema.ts`, `service.ts`.

## Specs

- S1. `BudgetItemInput` y `BudgetItemDraft` suman `variant_id`. `derive_budget_items` usa `resolve_variant` + `with_variant` y `unit_product_cost` sobre la receta efectiva, también al recalcular. La tupla `raw` pasa a una dataclass con nombre.
- S2. Se permite el mismo producto con dos sabores en un presupuesto.
- S3. Versiones: el snapshot JSON ya incluye `variant_id`/`variant_name` desde US-SAB-06; la vista de versión los muestra.
- S4. PDF y hash usan `display_name` (US-SAB-06); la plantilla del PDF no cambia. `budget_whatsapp_link` y `export_budgets` usan `display_name` y `csv_safe`.
- S5. Conversión a pedido: copia `variant_id` y `variant_name` al ítem del pedido y su snapshot con la receta efectiva. Si el sabor ya no existe o no está disponible → 422 en español y no se convierte nada.
- S6. Errores de admin en español con 422. Override de precio sobre un ítem con sabor se respeta como hoy.
- S7. Frontend: `BudgetWizard` y `BudgetEditPage` con `VariantSelect` (de US-SAB-05) por ítem; `BudgetDetailPage` y la vista de versión muestran el sabor.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | Cotización por sabor y `raw` como dataclass (S1, S2) | `domain/use_cases/derive_budget_items.py` | US-SAB-01 T3, US-SAB-06 T2 | Unit: 2 chocolate y 1 vainilla del mismo producto → dos ítems con su costo; sin sabor igual que hoy | pending |
| T2 | backend (API) | Alta, edición, patch y recálculo con `variant_id` (S1, S6) | `api/v1/budgets/schemas.py`, `router.py` | T1, US-SAB-06 T4 | Integración: producto con sabores sin `variant_id` → 422 en español; recalcular usa la receta efectiva; override respetado; versión guarda el sabor | pending |
| T3 | backend | WhatsApp y exporte con `display_name` (S4) | `api/v1/budgets/router.py` (`budget_whatsapp_link`, `export_budgets`) | T2 | Integración: el mensaje y el exporte dicen "Budín mediano · Chocolate"; textos con `csv_safe`; PDF con `display_name` y hash estable sin sabor | pending |
| T4 | backend | Conversión a pedido con sabor (S5) | `domain/use_cases/convert_budget_to_order.py` o `create_full_from_budget` | T2 | Integración: el pedido tiene los ítems con sus sabores, snapshot con extras y stock correcto; sabor borrado → 422 y nada convertido; presupuesto viejo convierte igual que hoy | pending |
| T5 | frontend | Tipos, esquema y service de presupuestos con `variant_id` | `modules/budgets/types.ts`, `schema.ts`, `service.ts` (+ tests) | T2 (contrato) | Vitest: el esquema exige sabor cuando el producto tiene sabores | pending |
| T6 | frontend | `VariantSelect` por ítem en wizard y edición (S7) | `BudgetWizard.tsx`, `BudgetEditPage.tsx` (+ tests) | T5, US-SAB-05 T8 | RTL: producto con sabores pide sabor; dos ítems del mismo producto con sabores distintos; presupuesto viejo igual que hoy | pending |
| T7 | frontend | Sabor en el detalle y en la vista de versión (S3, S7) | `BudgetDetailPage.tsx` (+ test) | T5 | RTL: el detalle y la versión dicen "Budín mediano · Chocolate" | pending |
| T8 | e2e | Presupuesto con sabor convertido en pedido | `backend/e2e/` | T4 | El e2e pasa | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` verdes.
- [ ] Presupuestos ya enviados mantienen su hash (sin sabor, `display_name` = nombre actual).
- [ ] Presupuestos anteriores se ven, editan, versionan y convierten igual que hoy.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 y US-SAB-06. Va después de US-SAB-05 solo para reutilizar `VariantSelect`; ya no depende técnicamente de los ítems de pedido de 05 (pasaron a 06).
- `budgets/router.py`, la conversión y el cliente de PDF los tocan #120, #121 y #123: mergearlos antes y partir de `create_full_from_budget`.

## Preguntas abiertas

- Ninguna propia.

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T5 a T7) las toma frontend-developer; las de backend y e2e, backend-developer.
- Arquitectura (2026-12-13): las versiones del presupuesto guardan `variant_id`/`variant_name` en su snapshot JSON (US-SAB-06).

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS9.
- L3 (2026-12-13): alineado con la arquitectura: nombres `variant_*`, `raw` como dataclass, sabor en versiones, conversión con 422 si el sabor ya no está, `VariantSelect` y e2e. PDF y hash con `display_name` vienen de US-SAB-06.
