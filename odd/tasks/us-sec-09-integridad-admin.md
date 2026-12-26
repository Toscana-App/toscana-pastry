# US-SEC-09 — Integridad en flujos de admin

Objetivo: que dos clics simultáneos del admin no dupliquen un import, no borren un ingrediente en uso ni pasen el tope diario de WhatsApp.
Branch: sugerida `fix/us-sec-09-integridad-admin`, sobre `main` con US-SEC-05 mergeada. Delivery: ask-on-risk. Runners: `uv run pytest -q`.
Capas: backend (api + domain + data). Esfuerzo: S-M.

## Historia

COMO admin de Pastelería Toscana
QUIERO que confirmar un import, borrar un ingrediente o mandar un WhatsApp sea seguro aunque se repita el clic
PARA no tener datos duplicados ni recetas rotas.

## Fuente de verdad

- Diseño: G9 y US-SEC-09 (#15, #17, #26).
- Doble check: "A ajustar (menor)": clave del advisory lock como constante y por bind parameter o `func.pg_advisory_xact_lock(...)` (nada de `text(f"...")`, `security.md` §13); transiciones como métodos de repositorio detrás de puertos de `domain`; conflictos 409 con `detail` en español.
- Código verificado en `main`:
  - `api/v1/imports/router.py:210-248`: chequea estado, inserta y recién después marca `confirmed`. **Hoy se puede confirmar desde `received` y desde `in_review`** (`domain/imports.py:12` `ImportStatus`: `received`, `in_review`, `confirmed`, `discarded`; no existe `confirming`). El diseño solo condiciona `status='received'`.
  - `api/v1/ingredients/router.py:185-198`: cuenta recetas activas y después borra (dos pasos); 409 hoy devuelve `{"impacted_recipes": n}`.
  - `data/repositories/sql_budget_repository.py:370-396` `record_whatsapp_sent_within_limit`: `INSERT ... SELECT WHERE count < limit` en READ COMMITTED.

## Specs

- S1. Import confirm: transición atómica previa a los inserts (`UPDATE ... WHERE id = :id AND status IN (<estados confirmables>) RETURNING`); sin fila → 409. Estado intermedio según P16.
- S2. Borrar ingrediente: un solo `UPDATE ... SET deleted_at = now() WHERE id = :id AND NOT EXISTS (receta activa)`; sin fila, una lectura distingue 404 de 409. Se mantiene el cuerpo del 409 (`impacted_recipes`).
- S3. Tope de WhatsApp: `pg_advisory_xact_lock(<constante con nombre>)` por bind parameter o `func`, antes del `INSERT ... SELECT`.
- S4. Las tres operaciones son métodos de repositorio detrás de puertos de `domain`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | domain + data + api | Confirm de import atómico (S1, S4) | `domain/imports.py` (puerto/estado), `data/repositories/sql_import_repository.py`, `api/v1/imports/router.py` | P16, US-SEC-05 | Integración con `asyncio.gather`: dos confirm → uno OK y un 409; filas creadas una sola vez | done |
| T2 | domain + data + api | Borrado condicional de ingrediente (S2, S4) | puerto en `domain/`, `data/repositories/sql_ingredient_repository.py`, `api/v1/ingredients/router.py` | US-SEC-05 | Integración concurrente: borrar mientras se crea una receta → nunca queda receta activa con ingrediente borrado; 404 y 409 correctos | done |
| T3 | data | Advisory lock en el tope de WhatsApp (S3) | `data/repositories/sql_budget_repository.py` | — | Integración concurrente con tope 1: dos envíos simultáneos → uno registrado | done |

## DoD

- [ ] TDD: cada test concurrente rojo en `main`.
- [ ] `uv run pytest -q` verde (los tests concurrentes corren contra Postgres).
- [ ] Sin `text(f"...")`; clave del lock como constante; 409 con `detail` en español.
- [ ] Si `confirming` entra en `ImportStatus`, revisar si la columna tiene restricción y sumar la migración que haga falta.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de US-SEC-05 (se apoya en el rollback de `get_db`).
- Comparte `imports/router.py` e `ingredients/router.py` con US-SEC-06.

## Preguntas abiertas

- P16 (cerrada 2026-12-12 por Gaspar: directo a `confirmed`): el confirm hoy acepta `received` e `in_review`. ¿La transición atómica pasa por un estado nuevo `confirming` (como propone el diseño) o va directo a `confirmed` antes de insertar? ¿Desde qué estados se puede confirmar?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master. Diferencia con el diseño: el confirm no parte solo de `received` y el estado `confirming` no existe.
- L2 (2026-12-12): T2 y T3 implementadas sobre la rama de US-SEC-05 (`fix/us-sec-05-transacciones-atomicas`, PR #121, sin mergear; a su vez sobre PR #110). T3: `pg_advisory_xact_lock(WHATSAPP_DAILY_LIMIT_LOCK_KEY)` con `func` antes del `INSERT ... SELECT`. T2: un `UPDATE ... WHERE NOT EXISTS` solo no alcanza en READ COMMITTED (si una receta se está guardando, el UPDATE espera su lock y evalúa el `NOT EXISTS` con la foto vieja), así que `soft_delete` primero bloquea la fila del insumo `FOR UPDATE` y después corre el UPDATE condicional; sin fila, cuenta recetas y lanza `IngredientInUseError` (409 con `detail` en español y `impacted_recipes`). Para que "nunca quede receta activa con insumo borrado" se cumpla del otro lado, `SQLProductRepository.create/update` bloquean `FOR SHARE` los insumos nuevos de la receta y rechazan los borrados (`ProductValidationError`, 422); las líneas que ya estaban en la receta no se validan, para no romper datos viejos. Esto toca `sql_product_repository.py`, fuera de la lista de archivos de T2. T1 queda bloqueada por P16.
- L3 (2026-12-12): P16 decidida por Gaspar: "Directo a confirmed". T1 implementada: puerto `ImportRepository.claim_status(import_id, tenant_id, allowed_from, status, confirmed_at)` con un único `UPDATE ... WHERE id AND tenant_id AND status IN (...) RETURNING`, sin commit; el confirm lo llama antes de los inserts (desde `received` o `in_review`) y todo se guarda en un solo commit. Si falla a mitad, el rollback de `get_db` deja el import pendiente. Sin estado nuevo ni migración. El segundo confirm concurrente recibe 409 "La importación ya fue confirmada." (o "fue descartada."). El descarte usa la misma transición condicional (antes podía pisar un confirm en curso). Nota: ningún código pone hoy un import en `in_review`.
