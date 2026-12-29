# Ola 1 — Nucleo stock/costo (compras + inventario)

Objetivo: (1.1) que el stock entre con documento — orden de compra por proveedor e insumos con recepcion parcial que acredita exactamente lo recibido y actualiza el costo de compra del insumo; (2) que el conteo fisico deje de ser ajuste suelto — sesiones de conteo con diferencias agrupadas y causadas, y sugerencia de reposicion derivada del consumo real de pedidos. Puerta de salida de la ola: recibir una orden acredita exactamente lo recibido y actualiza el costo de compra; cerrar una sesion de conteo genera ajustes solo por las diferencias, con causa.

Baseline auditado: `origin/main@5697a8260339ac5de8e2c8d9247ef90a92ff4dcc` (28/12/2026). El handoff citaba `7a5bac53` (28/12/2026); verificado como ancestro de `origin/main` (`git merge-base --is-ancestor`), por lo que la auditoria se hizo sobre el `origin/main` actual, que lo contiene. Rama de este ODD: `docs/ola1-nucleo-stock-costo` (worktree limpio, sin tocar el checkout `feature/auth-link-ui` con WIP ajeno). Sin codigo implementado por el scrum-master: este archivo + registro en Kanvas son el entregable de la sesion.

## Estado actual

Evidencia sobre `origin/main@5697a826` (28/12/2026):

- No existe `purchase_order`, orden de compra ni recepcion en backend, frontend ni specs (busqueda sin resultados en `backend/src`, `frontend/src`, `docs/specs`, `odd/tasks`). Lo unico cercano es el proveedor de la calculadora: `CalcSupplier` en `backend/src/domain/calc_settings.py:147` y CRUD en `backend/src/api/v1/calc/router.py:470-586` (`list_suppliers` :474, `create_supplier` :495, `update_supplier` :520, `delete_supplier` :569), con repo `backend/src/data/repositories/calc/sql_calc_supplier_repository.py`.
- El stock entra con motivo `compra` sin documento: `STOCK_REASONS = ("compra", "merma", "ajuste", "pedido", "anulacion")` en `backend/src/domain/models.py:25`; `Ingredient.price_per_unit: Decimal` en `backend/src/domain/models.py:160` (ORM `String` en `backend/src/data/models.py:155`) se edita suelto. El precio de producto se deriva en cada lectura de insumos y settings (regla del repo: nunca persistir precios derivados), asi que un costo viejo contamina precios, presupuestos y pedidos.
- Ajuste suelto ya existe: `POST /{ingredient_id}/stock` en `backend/src/api/v1/ingredients/router.py:211` y `GET /{ingredient_id}/movements` en `:235`; el dominio `backend/src/domain/stock.py:13-44` aplica motivo y rechaza stock negativo; `stock_status` (`:13-18`) computa `OK|LOW|EMPTY` por umbral. No hay sesion de conteo ni punto de reposicion: `LOW` es solo umbral.
- Contrato de dinero: `Money` es `long` de centavos en el borde (`backend/src/api/v1/money.py:68-70`, `cents_to_decimal` :19, `decimal_to_cents` :23); `Decimal` + `ROUND_HALF_UP` en dominio. Pagos/admin: mutaciones con `require_admin` (p. ej. `ingredients/router.py:216`).
- Sin specs de compras ni de conteo: `docs/specs/p02_ingredients.md` cubre CRUD de ingredientes, badges y ajuste suelto (`POST /ingredients/{id}/stock`, `GET .../movements`); `docs/specs/api_endpoints.md` no lista compras ni conteos. Migraciones: la ultima en `main` es `0035_refresh_token_successor.sql`; `0033` es un hueco sin uso en ninguna rama auditada y `0036+` esta libre (verificar de nuevo al despachar cada tarea: las migraciones son numeradas e inmutables y colisionan entre ramas paralelas).
- Frontend: modulo `frontend/src/modules/ingredients/{types,schema,service,hooks,components}/` y rutas `frontend/src/app/admin/ingredients/{page,[id],new,[id]/edit}`. No existe `frontend/src/modules/purchase-orders` ni rutas de compras/conteo.

## Specs

### S1 — Orden de compra (dominio + API) — Ola 1.1
Pedido: orden de compra por proveedor e insumos, con estados `borrador` -> `enviada` -> `recepcion_parcial` -> `cerrada` (valores en ingles snake_case en API/dominio; labels en espanol solo en UI). La recepcion parcial es un estado transitorio mientras quede remanente; la orden no se cierra con remanente sin anularlo explicitamente. Recibir de mas que lo ordenado (por linea) se rechaza en dominio. Sin cuentas corrientes de proveedor, pagos, remitos, Excel de compras ni extraccion automatica de comprobantes ARCA (fuera de Ola 1).
Contrato API (propuesta, `extra="forbid"`, admin, errores `HTTPException` con `detail` en espanol, paginacion `page`/`page_size` default 50 max 100):
- `POST /api/v1/purchase-orders` `{supplier_id, lines:[{ingredient_id, qty, unit_price}]}` -> `201` orden en `draft`. `qty` y `unit_price` se validan en dominio; `unit_price` via `Money` (centavos) en el borde.
- `GET /api/v1/purchase-orders?page&page_size&status?` y `GET /api/v1/purchase-orders/{id}` -> `{id, supplier_id, status, lines:[{ingredient_id, qty_ordered, qty_received, unit_price}], created_at, updated_at}` (campos computados solo-escritura del servidor).
- `PATCH /api/v1/purchase-orders/{id}` (solo en `draft`) para editar proveedor/lineas; `POST /{id}/send` `draft -> sent` (requiere >=1 linea y cantidades > 0).
UI: pantalla admin de listado y alta/edicion de orden (proveedor + lineas de insumos con cantidad y precio unitario), detalle con estado y remanente por linea. Chakra UI via MCP `chakra-ui`, estructura `frontend/src/modules/purchase-orders/{types,schema,service,hooks,components}/`.

### S2 — Recepcion parcial y costo vigente — Ola 1.1
Pedido: recepcion por lineas que acredita stock con motivo `compra` (reutiliza `apply_movement`, `domain/stock.py:21`, sin logica de negocio en SQL) y actualiza el costo de compra del insumo segun lo recibido. La recepcion solo es valida desde `sent`/`partially_received`; cada linea recibe `qty_received <= qty_ordered - qty_received_previa`; al completar todas las lineas el estado pasa a `closed`, si no a `partially_received`. Cierre con remanente: `POST /{id}/close` exige `void_remaining: true` explicito; sin el flag -> `409`.
Contrato API: `POST /api/v1/purchase-orders/{id}/receive` `{lines:[{ingredient_id, qty_received, unit_price?}]}` -> `200` orden actualizada + movimientos generados (qty_delta = recibido, reason=`compra`, ref = id de la orden). No acepta campos calculados del cliente (`stock_qty`, `price_per_unit`, totales).
UI: en el detalle de la orden, recepcion por linea con cantidades a recibir y precio recibido; el servidor devuelve el nuevo stock y costo, la UI no recalcula precios.

### S3 — Sesiones de conteo fisico — Ola 1.2
Pedido: sesion de conteo sobre una seleccion de insumos: esperado (stock al abrir la sesion) vs fisico, diferencias agrupadas por fecha/causa. Abrir una sesion congela el esperado; cargar el fisico no toca stock hasta el cierre; cerrar genera un ajuste por cada diferencia (`apply_movement` con reason `ajuste`, ref = id de sesion) solo donde `fisico != esperado`, con causa obligatoria. Sesiones sin diferencias no generan movimientos.
Contrato API (admin): `POST /api/v1/count-sessions` `{ingredient_ids:[...]}` -> `201` sesion `open` con lineas `{ingredient_id, expected_qty, counted_qty: null}`; `GET /api/v1/count-sessions?page&page_size&status?` y `GET /{id}`; `PATCH /{id}/lines` `{lines:[{ingredient_id, counted_qty, cause?}]}` (solo `open`); cada linea devuelta incluye `difference`, calculada por el servidor; `POST /{id}/close` -> `200` sesion `closed` + ajustes generados.
UI: listado y creacion de sesion (seleccion multiple de insumos), pantalla de conteo (esperado vs fisico, diferencia calculada por el servidor, causa por linea), cierre con resumen de diferencias y ajustes.

### S4 — Sugerencia de reposicion — Ola 1.2
Pedido: en el detalle del insumo, sugerencia de reposicion derivada del consumo real de pedidos en una ventana configurable: el dominio agrega `stock_movements` con reason `pedido` (salidas reales) en la ventana y propone cantidad a reponer (consumo promedio por dia x dias de cobertura, segun parametros de dominio; la cantidad sugerida nunca se persiste como precio ni como stock). No se usa el stock actual ni el umbral `LOW` como base de la sugerencia.
Contrato API (admin): `GET /api/v1/ingredients/{ingredient_id}/replenishment-suggestion?window_days={n}` -> `{ingredient_id, window_days, consumed_qty, avg_daily_consumption, suggested_qty, suggested_until}`. Sin movimientos de consumo en la ventana -> `suggested_qty = 0` con `consumed_qty = 0` (no error). UI: tarjeta en `IngredientDetailPage` con consumo del periodo, promedio diario y cantidad sugerida.

### S5 — Transversal
Reglas de repo aplicables a todas las tareas: cero logica de negocio en SQL/transacciones (dominio decide; repo = primitivas de persistencia); `Money` en centavos en el borde, `Decimal` en dominio; autorizacion por objeto y mutaciones admin; migraciones numeradas e inmutables; tests TDD (unit >90% en dominio, integracion por endpoint); frontend Chakra via MCP `chakra-ui` y estructura `modules/<feature>/{types,schema,service,hooks,components}`; precios nunca persistidos derivados (el costo de compra del insumo es dato de insumo, no precio de producto). Cualquier dependencia nueva o cambio de spec requiere OK explicito del dueno.

## Decisiones

- **D1 — D-compras-proveedor** (bloquea T1/T2). Decision: reutilizar `CalcSupplier` (`domain/calc_settings.py:147`, CRUD `calc/router.py:470-586`) como unico registro de proveedores y referenciarlo por `supplier_id` desde `purchase_orders` (sin tercer registro). Alternativa: registro de proveedores propio (rechazada: duplica datos y diverge de la calculadora). Aprobada por Gaspar (2026-12-28).
- **D2 — D-compras-costo** (bloquea T3). Decision: ultimo costo recibido (la ultima recepcion actualiza `Ingredient.price_per_unit`); es simple, auditable y coincide con "segun lo recibido" de la spec. Alternativa: promedio ponderado por stock (mas fiel, exige guardar stock previo al acreditar y un criterio de ajuste cuando el stock es 0). Aprobada por Gaspar (2026-12-28).
- **D3 — D-inventario-causas** (bloquea T5/T6). Decision: catalogo cerrado en dominio (`merma`, `rotura`, `error_carga`, `devolucion`, `otro` — nombre final a definir en la tarea) para poder agrupar y auditar; texto libre solo en un campo complementario opcional. Alternativa: texto libre (simple pero no permite agrupar por causa). Aprobada por Gaspar (2026-12-28).
- **D4 — D-inventario-ventana** (bloquea T5/T7). Decision: ventana por defecto 30 dias, editable por query param `window_days` en la API y por setting del admin (nuevo setting, sin dependencia nueva). Alternativa: ventana fija 30 dias sin configuracion. Aprobada por Gaspar (2026-12-28).
- **D5 — Dependencias / cambios de spec.** Ninguna dependencia nueva propuesta en Ola 1. Cambios a `docs/specs/*` (api_endpoints, p02) se hacen en T0 sin OK adicional (reflejan la spec aprobada de la ola); cualquier cambio de contrato posterior requiere OK explicito del dueno. Aprobada por Gaspar (2026-12-28).
- **D6 — consumo neto de anulaciones** (bloquea T5/T7). Decision: restar `anulacion` del consumo `pedido` (`domain/use_cases/order_stock_effects.py`). Aprobada por Gaspar (2026-12-28).
- **D7 — movimientos durante un conteo abierto** (bloquea T5/T6). Decision: ajuste = contado - esperado, avisando al cerrar que insumos se movieron; puede dar mal segun cuando se conto. Aprobada por Gaspar (2026-12-28).
- **D8 — runner de navegador** (bloquea los casos FE automatizados de T4/T8). Decision: `@playwright/test` como devDependency (dependencia nueva; reemplaza lo dicho en D5). Aprobada por Gaspar (2026-12-28).
- **D9 — reenvio de recepcion parcial** (bloquea T3). Decision: `Idempotency-Key` en `receive`. Aprobada por Gaspar (2026-12-28).
- **D10 — borrar proveedor o insumo con orden abierta** (bloquea T2). Decision: `409`. Aprobada por Gaspar (2026-12-28).

Casos de prueba: `odd/tasks/ola1_e2e_test_cases.md` (criterio de aceptacion de T1-T8; cada caso verifica en la DB).

## Tasks

1 tarea = 1 PR. Rama Git Flow (`feature/*`, `docs/*`; nunca `feat/`). Draft PR desde el primer commit. DoD comun: TDD (test rojo antes del codigo), `uv run pytest -q` verde en backend (o `npx tsc --noEmit` + `npx eslint src` + `npm test` + `npm run build` en frontend), cero logica en SQL, sin campos calculados aceptados del cliente, Elyx `.elyx` actualizado y stamped si la tarea toca fuentes de `odd/elyx/design/sync.json`. Frontend solo cuando el contrato que consume esta en main con CI verde.

| ID | Kanvas | Titulo | Rama | BE/FE | Specs | Depende de | Status |
|----|--------|--------|------|-------|-------|------------|--------|
| T0 | STK-01 | Docs: spec de compras + conteo y contratos API | `docs/ola1-stock-costo-specs` | docs | S1-S4 | — | OPEN |
| T1 | STK-02 | Dominio: orden de compra (estados, recepcion parcial, sobre-recepcion) | `feature/purchase-order-domain` | backend | S1, S2 | T0, D1 | OPEN |
| T2 | STK-03 | Backend: persistencia + API de ordenes de compra (CRUD/envio) | `feature/purchase-orders-api` | backend | S1 | T1, D1 | OPEN |
| T3 | STK-04 | Backend: recepcion parcial -> stock `compra` + costo vigente | `feature/purchase-order-receive` | backend | S2 | T2, D2 | OPEN |
| T4 | STK-05 | Frontend: listado, alta y detalle de ordenes de compra (con recepcion) | `feature/purchase-orders-ui` | frontend | S1, S2 | T2, T3 | OPEN |
| T5 | STK-06 | Dominio: sesiones de conteo + sugerencia de reposicion | `feature/count-session-domain` | backend | S3, S4 | T0, D3, D4 | OPEN |
| T6 | STK-07 | Backend: persistencia + API de sesiones de conteo (cierre -> ajustes) | `feature/count-sessions-api` | backend | S3 | T5, D3 | OPEN |
| T7 | STK-08 | Backend: endpoint de sugerencia de reposicion en detalle de insumo | `feature/replenishment-suggestion-api` | backend | S4 | T5, D4 | OPEN |
| T8 | STK-09 | Frontend: sesiones de conteo + tarjeta de sugerencia en detalle de insumo | `feature/count-sessions-ui` | frontend | S3, S4 | T6, T7 | OPEN |

### T0 — Docs (STK-01)
Archivos: `docs/specs/api_endpoints.md` (nuevas rutas S1-S4), `docs/specs/p02_ingredients.md` (seccion compras + conteo), `docs/specs/master_plan.md` (entrada Ola 1), este ODD. Commits esperados: `docs(specs): contratos de compras y conteo fisico (Ola 1)`. Criterios: las 4 specs quedan con rutas, estados y reglas de rechazo; ninguna implementacion.

### T1 — Dominio orden de compra (STK-02)
Archivos: `backend/src/domain/purchase_orders.py` (nuevo), `backend/tests/unit/domain/test_purchase_orders.py` (nuevo). Sin migracion ni API. Commits: `feat(purchases): dominio de orden de compra con recepcion parcial`. Criterios: matriz de transiciones `draft->sent->partially_received->closed` testeada; sobre-recepcion por linea rechazada en dominio; cierre con remanente sin anulacion explicita rechazado; recepcion solo desde `sent`/`partially_received`. DoD: dominio >90%, cero imports de `data`.

### T2 — API ordenes de compra (STK-03)
Archivos: `backend/migrations/0036_purchase_orders.sql`, `backend/src/data/models.py` (ORM), `backend/src/data/repositories/sql_purchase_order_repository.py`, `backend/src/api/v1/purchase_orders/{router,schemas,dependencies}.py`, registro en `backend/src/main.py`, `backend/tests/integration/api/test_purchase_orders_api.py`. Commits: `feat(purchases): migracion 0036 y API de ordenes de compra`. Criterios: CRUD + envio solo admin; `extra="forbid"`; dinero en centavos; repo solo primitivas. Verificar numero de migracion en `main` al despachar (colisiones entre ramas paralelas).

### T3 — Recepcion (STK-04)
Archivos: extension de `backend/src/api/v1/purchase_orders/router.py`, `backend/src/domain/purchase_orders.py` (criterio de costo segun D2), escritura atomica con un solo commit (ADR 0003; `add_movement` confirma por linea, no se reutiliza tal cual), tests de integracion de recepcion. Commits: `feat(purchases): recepcion parcial acredita stock y actualiza costo`. Criterios: recibir acredita exactamente lo recibido con reason `compra` y ref a la orden; sobre-recepcion 422; al completar todas las lineas -> `closed`; cierre con remanente exige anulacion explicita; costo actualizado segun D2. DoD de Ola 1 (parcial): primera mitad de la puerta de salida.

### T4 — UI compras (STK-05)
Archivos: `frontend/src/modules/purchase-orders/{types,schema,service,hooks,components}/`, rutas `frontend/src/app/admin/compras/{page,[id],new}`, tests vitest. Commits: `feat(purchases-ui): gestion de ordenes de compra y recepcion`. Criterios: solo consume la API de T2/T3; Chakra via MCP `chakra-ui`; recepcion por linea sin recalcular precios en cliente; Elyx en sync si toca fuentes listadas.

### T5 — Dominio conteo + sugerencia (STK-06)
Archivos: `backend/src/domain/count_sessions.py` (nuevo), `backend/tests/unit/domain/test_count_sessions.py` (nuevo). Commits: `feat(inventory): dominio de sesiones de conteo y sugerencia de reposicion`. Criterios: esperado congelado al abrir; cierre genera ajuste solo por diferencias, con causa; catalogo cerrado segun D3; sugerencia desde movimientos `pedido` en ventana segun D4 (sin consumo -> sugerido 0). Corre en paralelo con T1-T3.

### T6 — API sesiones de conteo (STK-07)
Archivos: `backend/migrations/0037_count_sessions.sql`, ORM + `backend/src/data/repositories/sql_count_session_repository.py`, `backend/src/api/v1/count_sessions/{router,schemas,dependencies}.py`, registro en `backend/src/main.py`, tests de integracion. Commits: `feat(inventory): migracion 0037 y API de sesiones de conteo`. Criterios: cierre genera ajustes solo por diferencias con causa (reason `ajuste`, ref a sesion); sin diferencias, cero movimientos; mutaciones admin.

### T7 — Sugerencia de reposicion (STK-08)
Archivos: `GET /ingredients/{id}/replenishment-suggestion` en `backend/src/api/v1/ingredients/router.py` + schemas, repo de movimientos de consumo, tests de integracion. Commits: `feat(inventory): endpoint de sugerencia de reposicion por consumo real`. Criterios: usa solo movimientos reason `pedido` en la ventana; ventana por defecto segun D4; sin consumo -> `suggested_qty=0`.

### T8 — UI conteo + sugerencia (STK-09)
Archivos: `frontend/src/modules/count-sessions/{types,schema,service,hooks,components}/`, rutas `frontend/src/app/admin/conteo/{page,[id]}`, tarjeta de sugerencia en `frontend/src/modules/ingredients/components/IngredientDetailPage.tsx`, tests vitest. Commits: `feat(inventory-ui): sesiones de conteo y sugerencia de reposicion`. Criterios: consume T6/T7; Chakra via MCP; la diferencia se muestra tal como la devuelve el servidor; Elyx en sync.

Prioridad y orden de despacho: T0 -> T1 -> T2 -> T3 -> T4 (Ola 1.1, prioridad 1); en paralelo T5 -> T6/T7 -> T8 (Ola 1.2, prioridad 2). Backend antes que frontend y contrato antes que UI en ambas cadenas. D1-D10 aprobadas (2026-12-28); cada tarea se despacha recien cuando el dueno la pasa a `todo` en el board.

## Status

- ODD creado y tareas registradas en Kanvas (ver Log). Ninguna tarea implementada: todas `OPEN` / Kanvas `proposed`.
- Puerta de salida de la ola (DoD de Ola 1, no de una tarea unica): recibir una orden acredita exactamente lo recibido y actualiza el costo de compra (T3); cerrar una sesion de conteo genera ajustes solo por las diferencias, con causa (T6).

## Log

- **L1 — 2026-12-28 (handoff product-analyst -> scrum-master):** Ola 1 ponderada recibida con baseline `7a5bac53`; auditada sobre `origin/main@5697a826` (ancestro verificado). Trabajo desde worktree limpio `docs/ola1-nucleo-stock-costo`; el checkout `feature/auth-link-ui` con WIP ajeno no se toco. Hallazgos: sin compras ni conteo en codigo/specs; `CalcSupplier` como unico registro de proveedores; ajuste suelto y `stock_status` existentes; migraciones libres desde `0036`.
- **L2 — 2026-12-28 (Kanvas):** el CLI `.agents/skills/kanvas/kanvas.py` no existe en ninguna rama auditada; se uso el fallback documentado en la skill `toscana-pastry` (edicion acotada de `kanvas.json` preservando formato, verificar con `git diff` solo el cambio intencionado, commit por edicion). Se agrego el grupo `STK` (Stock / costo) porque ninguno existente (CP/ON/AF/WH/GS/DA/IMG/CFG/DS) lo cubre. Tareas `STK-01..STK-09` en estado `proposed`; `proposed -> todo` queda para el dueno en el board.
- 2026-12-28: casos e2e Given/When/Then en `odd/tasks/ola1_e2e_test_cases.md` (definidos, no ejecutados). Abre D6-D9, pendientes de OK del dueno.
- 2026-12-28: revision de backend-developer y frontend-developer (sin cambios de codigo). Casos 46 -> 56, `/close` sin flag fijado en 409, `difference` en S3, D10 nueva. Para T0: formas de respuesta de S1-S4, formula y limites de la sugerencia (D4), columnas de 0036/0037, semantica de `PATCH`, serializacion Money/Qty.
- 2026-12-28: Gaspar aprueba D1-D10 segun las recomendaciones (D2 = ultimo costo; D8 habilita `@playwright/test` como devDependency).
- **L3 — 2026-12-28 (T0/STK-01, docs):** contratos S1-S4 fijados en `docs/specs/api_endpoints.md` (§OLA 1: formas lista/detalle, enums, ids de linea, `supplier_name`, Money centavos / Qty string, paginacion default 50 max 100, errores `HTTPException` en espanol, columnas de `0036`/`0037`, semantica de `PATCH`, respuesta de `receive` e `Idempotency-Key`, catalogo D3, lineas sin contar, stock negativo, formula y limites de la sugerencia, borrado bloqueado D10). Resumen en `docs/specs/p02_ingredients.md` y entrada Ola 1 en `docs/specs/master_plan.md`. BE-PO-18, BE-PO-19, BE-CS-12 y BE-CS-13 quedaron con la recomendacion de los casos e2e, marcadas como pendientes de confirmacion del dueno (no aprobadas). Sin codigo ni migraciones; `odd/tasks/ola1_e2e_test_cases.md` sin cambios.
- **L4 — 2026-12-29 (STK-01, auditoria de specs):** contratos cruzados con `.claude/rules/`, ADR 0001-0008 y `docs/specs/security.md`. Corregido: FK de proveedor contra D10 (`ON DELETE SET NULL` + `supplier_name` guardado), idempotencia de `receive` atada a la orden, commit unico y locks (ADR 0003), topes de entrada, `now` inyectado y parametros `{<recurso>_id}`. Pendiente de confirmacion del dueno: los topes, el snapshot de proveedor y `422` (casos e2e) frente a `409` (`fastapi.md`) para stock insuficiente.
- **L5 — 2026-12-29:** Gaspar aprueba BE-PO-18 (sin precio vale el ordenado), BE-PO-19 (cerrar `sent` sin recibir: 409 sin `void_remaining`), BE-CS-12 (carga parcial) y BE-CS-13 (causa sin diferencia: 422). Reemplaza la nota de pendientes de L3.
- **L6 — 2026-12-29:** Gaspar aprueba los topes de entrada: cantidad <= 1000000 (`MAX_STOCK_QTY`) y precio <= 1000000000 centavos (`MAX_UNIT_PRICE_CENTS`), ya fijados en `api_endpoints.md` §OLA 1.
- **L7 — 2026-12-29:** Gaspar aprueba guardar `supplier_name` en la orden (`supplier_id` pasa a `null` al borrar el proveedor) y `422` para stock insuficiente al cerrar un conteo (excepcion al `409` de `.claude/rules/fastapi.md`). Sin decisiones pendientes en T0.
- **L8 — 2026-12-29:** comentarios menores del code-reviewer resueltos en PR #233. Gaspar aprueba BE-CS-06 (cerrar conteo con lineas sin contar: 422). Casos e2e definidos, no ejecutados (se corren con T1-T8).
