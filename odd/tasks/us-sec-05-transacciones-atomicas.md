# US-SEC-05 — Transacciones atómicas

Objetivo: que un endpoint que falla no deje escrituras a medias confirmadas (cupón consumido sin orden, orden huérfana al convertir un presupuesto).
Branch: sugerida `fix/us-sec-05-transacciones-atomicas`, **sobre `main` con PR #110 mergeado**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: backend (data + domain + api) + docs (ADR). Esfuerzo: M.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que un pedido o una conversión que falla no deje datos a medias
PARA no perder usos de cupones ni tener órdenes duplicadas o huérfanas.

## Fuente de verdad

- Diseño: G5 y US-SEC-05 (A1, #6, #27). Decisión D6. ADR propuesto 0003.
- Doble check: "Cumple", con ajustes: el método nuevo es un puerto en `domain` implementado en `data` (como `apply_decision`, ADR 0001); test del `DatabaseQueryTimeoutError` de #110; conflicto → 409.
- Código verificado en `main`:
  - `backend/src/data/db.py:38-49`: `get_db` sin `except`; el `finally` hace `commit()` tras el reset de RLS también si el endpoint falló.
  - `backend/src/api/v1/orders/router.py:514`: `claim_use` antes de `Order.place_portal` (`:532`).
  - `backend/src/domain/use_cases/convert_budget_to_order.py:94-96`: `create_full` confirma antes de `mark_converted`.
- PR #110 (abierto) toca `data/db.py` y agrega el handler 503 de `DatabaseQueryTimeoutError`.

## Specs

- S1. `get_db`: `except Exception: await session.rollback(); raise` antes del reset de RLS, que sigue en su propia transacción.
- S2. Cupón: `claim_use` después de `Order.place_portal` y justo antes de `add_with_idempotency`, en la misma transacción.
- S3. Conversión: un método de repositorio (puerto en `domain`, implementación en `data`) hace `UPDATE budgets SET order_id = :id WHERE id = :budget AND order_id IS NULL` y los inserts con un único commit; sin filas → rollback y `BudgetAlreadyConvertedError` → 409 con `detail` en español.
- S4. ADR 0003 (proposed): arreglos puntuales sin Unit of Work (D6).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (data) | Rollback en `get_db` (S1) | `data/db.py`, test de integración nuevo en `tests/integration/data/` | PR #110 mergeado | Escritura + excepción → sin fila; `DatabaseQueryTimeoutError` revierte antes del 503 | done |
| T2 | backend (api) | Orden del claim del cupón (S2) | `api/v1/orders/router.py` | T1 | Cupón `max_uses=1` y `place_portal` que falla → `uses` queda en 0 | done |
| T3 | domain | Puerto nuevo para "marcar presupuesto e insertar orden" (S3) y fakes de test | `domain/repositories.py` (o el módulo del puerto de presupuestos), fakes en `tests/` | — | El use case no ve SQL | done |
| T4 | data | Implementación del puerto con un único commit (S3) | `data/repositories/sql_budget_repository.py` y/o `sql_order_repository.py` | T3 | Integración: si el UPDATE no afecta filas, no queda orden | done |
| T5 | domain + api | `ConvertBudgetToOrder` usa el puerto; el router mapea a 409 | `domain/use_cases/convert_budget_to_order.py`, router de presupuestos | T4 | Dos conversiones concurrentes (`asyncio.gather`) → una orden y un 409 | done |
| T6 | docs | ADR 0003 (S4) | `docs/adr/0003-*.md` | P8 | Un párrafo, estado `proposed`, formato de `ADR-FORMAT.md` | done |

## DoD

- [ ] TDD por tarea.
- [ ] Suite completa y e2e verdes (riesgo: algún endpoint puede depender del commit al fallar; revisar los que escriben y después lanzan `HTTPException`).
- [ ] Sin SQL en `domain`.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por PR #110** (mismo `data/db.py`).
- US-SEC-09 se apoya en el rollback de `get_db`: va después.
- Comparte `orders/router.py` con US-SEC-06 y US-SEC-07.

## Preguntas abiertas

- P8 (D6): ¿confirmás arreglos puntuales (rollback en `get_db` + métodos combinados) en vez de un Unit of Work general?
- P9: ¿se mergea PR #110 antes que esta US?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño y el doble check.
- L2 (2026-12-12): implementada sobre la rama de PR #110 (`feat/db-statement-timeout`, sin mergear); el PR la incluye hasta que #110 entre a `main`. P8 (arreglos puntuales sin Unit of Work) tomada con la recomendación del diseño, a confirmar por Gaspar: ADR 0003 queda `Propuesta`. El puerto de T3 es `OrderRepository.create_full_from_budget(order, budget_id)` (inserta la orden, `UPDATE budgets ... WHERE order_id IS NULL` y un único commit); `BudgetRepository.mark_converted` queda sin uso en la conversión. El 409 de conversión repetida pasa a `detail` en español (el frontend no leía `already_converted`). Revisión del riesgo del DoD: los endpoints que escriben y después lanzan `HTTPException` usan repositorios o use cases que ya confirman por su cuenta; no se encontró ninguno que dependiera del commit de `get_db` al fallar.
