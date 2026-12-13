# US-SAB-07 — Sabores en presupuestos

Objetivo: que cada línea de un presupuesto tenga su sabor y su precio, que el PDF y el WhatsApp lo muestren y que al convertir a pedido cada línea conserve el sabor.
Branch: sugerida `feat/us-sab-07-presupuestos`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, tests de `pdfgenerator/`.
Capas: backend, frontend. Esfuerzo: M. Prioridad: 4 (carril admin, después de US-SAB-05).

## Historia

COMO dueña
QUIERO elegir el sabor y la cantidad de cada línea del presupuesto
PARA mandarle al cliente un presupuesto exacto y convertirlo en pedido sin volver a cargarlo.

## Fuente de verdad

- Propuesta, Modelo de datos (`budget_items`), Cambios de API (Presupuestos) y US-SAB-07. Decisión D5.
- Código verificado en `main` (c6f2c36), bajo `backend/src/`:
  - `api/v1/budgets/schemas.py:11` `BudgetItemInput` (`product_id`, `qty`, `price_override`), `extra="forbid"`; usado por `BudgetCreate`, `BudgetUpdate` y `BudgetItemsPatch`.
  - `domain/use_cases/derive_budget_items.py`: `BudgetItemDraft` y `DeriveBudgetItems` cotizan con `unit_product_cost` (`domain/budget_pricing.py`).
  - `domain/use_cases/convert_budget_to_order.py`: arma `OrderItem` y snapshot con `price_order_item` por línea.
  - `data/pdf/client.py:13` `budget_pdf_payload` (ítems con `product_name`); `domain/pdf.py:23` `budget_content_hash` decide si el PDF guardado se regenera.
  - `api/v1/budgets/router.py`: `create_budget`, `update_budget`, `patch_budget_items`, `recalculate_budget`, `convert_to_order`, `budget_whatsapp_link`, `export_budgets`.
  - `data/models.py:283` `BudgetVersionORM.snapshot` (versiones del presupuesto en texto).
  - Frontend: `modules/budgets/components/BudgetWizard.tsx`, `BudgetEditPage.tsx`, `BudgetDetailPage.tsx`, `modules/budgets/types.ts`, `schema.ts`, `service.ts`.

## Specs

- S1. `BudgetItemInput` acepta `flavor_id`; la línea guarda `flavor_id` y `flavor_name`; se permiten varias líneas del mismo producto con sabores distintos; mismos errores 422 que US-SAB-03.
- S2. El costo y precio de cada línea salen de la receta del sabor (también al recalcular).
- S3. PDF, WhatsApp y respuestas muestran "Budín mediano · Chocolate".
- S4. La conversión a pedido conserva sabor y nombre en cada línea.
- S5. Presupuestos anteriores sin sabor se ven, recalculan y convierten igual que hoy.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (dominio) | Borrador y cotización de línea con sabor (S1, S2) | `domain/use_cases/derive_budget_items.py`, `domain/budget_pricing.py`, `domain/budgets.py` | US-SAB-01 T3 | Unit: 2 chocolate y 1 frambuesa → dos líneas con su precio y total correcto | pending |
| T2 | backend (API) | Alta, edición, patch y recálculo con `flavor_id` (S1, S2) | `api/v1/budgets/schemas.py`, `api/v1/budgets/router.py` | T1, US-SAB-06 T3 | Integración: línea de producto con sabores sin `flavor_id` → 422 `flavor_required`; recalcular usa la receta del sabor | pending |
| T3 | backend | PDF y hash con sabor (S3) | `data/pdf/client.py`, `domain/pdf.py`, plantilla en `pdfgenerator/` si hace falta | T2 | Integración: el PDF lleva el sabor por línea; cambiar el sabor de una línea cambia `budget_content_hash` | pending |
| T4 | backend | WhatsApp y exportación con sabor (S3) | `api/v1/budgets/router.py` (`budget_whatsapp_link`, `export_budgets`) | T2 | Integración: el mensaje dice "Budín mediano · Chocolate"; texto con `csv_safe` | pending |
| T5 | backend | Conversión a pedido con sabor (S4) | `domain/use_cases/convert_budget_to_order.py` | T2, US-SAB-05 T1 y T2 | Integración: el pedido tiene las mismas dos líneas con sus sabores y snapshot de la receta del sabor; presupuesto viejo convierte igual que hoy | pending |
| T6 | frontend | Tipos, esquema y service con sabor | `modules/budgets/types.ts`, `schema.ts`, `service.ts` (+ tests) | T2 (contrato) | Vitest: el esquema exige sabor cuando el producto tiene sabores | pending |
| T7 | frontend | Selector de sabor por línea en wizard y edición; sabor en el detalle | `BudgetWizard.tsx`, `BudgetEditPage.tsx`, `BudgetDetailPage.tsx` (+ tests) | T6 | RTL: producto con sabores pide sabor por línea; dos líneas del mismo producto con sabores distintos; presupuesto viejo se ve igual | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src` y tests de `pdfgenerator/` verdes.
- [ ] Presupuestos anteriores sin cambios visibles.
- [ ] Un PR con CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Depende de US-SAB-01 y US-SAB-06; T5 depende de US-SAB-05 T1 y T2.
- `api/v1/budgets/router.py` lo tocan #115, #120, #121 y #123; #121 cambia la conversión a pedido a una sola escritura (`create_full_from_budget`). Partir de esa versión.

## Preguntas abiertas

- Para arquitectura: si `BudgetVersionORM.snapshot` (versiones del presupuesto) tiene que guardar el sabor de cada línea.

## Preguntas resueltas

- PS9 (Gaspar, 2026-12-13): las tareas de frontend (T6 y T7) las toma frontend-developer; las de backend, backend-developer.

## Log

- L1 (2026-12-13): backlog creado por el Scrum Master.
- L2 (2026-12-13): Gaspar respondió PS9: frontend-developer toma las tareas de frontend.
