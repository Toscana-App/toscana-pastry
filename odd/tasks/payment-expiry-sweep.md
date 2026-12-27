# Payment expiry sweep — barrido periódico del vencimiento de pago de 24 h

Objetivo: que un pedido del portal con pago Mercado Pago pendiente venza a las 24 h aunque el cliente nunca vuelva a iniciar ni consultar el pago, liberando la cuota del cupón y dejando la cola de admin real. Backend únicamente, sin dependencias nuevas.
Baseline: `origin/main` @ `46696c02` (2026-12-27). Supersede el T13/PM1 de `odd/tasks/us-mail-01-avisos-de-estado.md` (mismo barrido, ya no condicionado a US-MAIL-01). Si US-MAIL-01 se mergea, el vencimiento por barrido escribe el outbox por el mismo camino de T4 de esa US; si no, el criterio 1 se verifica sin outbox.
Branch: `feature/payment-expiry-sweep` sobre `origin/main`. Delivery: 1 PR (T1–T4), draft desde el primer commit.

## Estado actual (evidencia en origin/main)

- La regla vive en el dominio: `backend/src/domain/order.py:236` `is_payment_expired`, con `PAYMENT_EXPIRY = 24 h` en l. 30. Exige `payment_method == MERCADOPAGO`, `status == NEW`, no pagado, `payment_status == PENDING` y `now - created_at >= 24 h`.
- Único llamador: `_expire_if_due` en `backend/src/api/v1/orders/router.py:240-245`, invocado solo desde `POST /orders/{id}/payment` (l. 259) y `GET /orders/{id}/payment` (l. 333). Ningún otro camino expira: si el cliente no vuelve, el pedido queda para siempre `new`/`PENDING`.
- Aplicación de la transición: `SQLOrderRepository.expire_pending_payment` (`backend/src/data/repositories/sql_order_repository.py:424-457`): `UPDATE` con guard de estado (`status NEW`, `paid_at IS NULL`, `payment_status PENDING`) → `cancelled`/`FAILED`, y si `rowcount == 1` libera el cupón (`uses - 1`, con `uses > 0`). El guard optimista ya existe; la decisión de tiempo la toma el llamador, no el SQL.
- El cupón se consume al crear el pedido: `router.py:578` (`claim_use`, en la misma transacción del alta).
- Sin scheduler ni tarea de fondo: `backend/src/main.py:67-80` el `lifespan` valida config, inicializa schema y cierra el cliente PDF. Sin hits de `scheduler`/`asyncio.create_task` en `backend/src/` salvo comentario.
- RLS: `backend/migrations/0018_rls_role_policies.sql` cubre `orders` con `app.current_role` en `admin`/`customer`/`negocio`; un proceso sin usuario no ve filas. `backend/src/data/db.py:132-134` resetea los GUC en `get_db`. No existe política de sistema (`'system'`).
- Migraciones en `main`: hasta `0032`. US-BAJA-01 reserva `0033` en su ODD y US-MAIL-01 su migración provisoria es `0038`: el número de esta migración se toma de `main` al implementar, verificando PRs abiertos.
- US-MAIL-01 (no mergeada) define en S2/S3/S5 que todo cambio de estado escribe el outbox en el mismo commit y que el despachador corre en el lifespan con política RLS de sistema. Este ODD no depende de ella; si conviven, el use case de vencimiento es el punto único de escritura.

## Specs

- **S1. Barrido periódico.** Una tarea en el `lifespan` corre el barrido cada 5 minutos (intervalo configurable), con sesión propia por corrida y contexto de sistema para RLS. Apagable por configuración; apagado en tests por defecto. Cada corrida registra cuántos pedidos expiró. No hay endpoint interno ni disparador externo.
- **S2. Candidatos por estado, decisión en el dominio.** El repositorio expone una primitiva de lectura de candidatos por estado (`new` + `PENDING` + sin pago), **sin filtro de 24 h en SQL**. La decisión de vencimiento la toma `is_payment_expired` (dominio) para cada candidato. Cero lógica de negocio en consultas ni transacciones.
- **S3. Aplicación idempotente.** La transición se aplica con el guard optimista existente (`rowcount == 1`): dos corridas, o barrido + retorno simultáneo del cliente, expiran una sola vez y el cupón se libera exactamente una vez. El barrido reutiliza el mismo camino de cancelación que `_expire_if_due` (use case compartido), no una copia de la lógica.
- **S4. Alcance.** Solo pedidos elegibles por `is_payment_expired`. Pedidos de menos de 24 h, pagados, confirmados o cancelados quedan intactos. No cambia el plazo de 24 h ni vencimientos de otras entidades.
- **S5. Integración con US-MAIL-01 (si está en main).** El vencimiento por barrido produce el mismo aviso de cancelación por vencimiento que el retorno del cliente (mismo use case de escritura del outbox). Si US-MAIL-01 no está mergeada, el barrido no escribe outbox y no se introduce dependencia de ella.

## Decisiones

- **D1. Patrón de disparo: tarea en lifespan** (aprobada por Gaspar, 2026-12-27). No endpoint interno protegido. Reusa el precedente de US-MAIL-01 S3.
- **D2. ODD nuevo; US-MAIL-01 T13 superseded** (aprobada por Gaspar, 2026-12-27). No absorción como T-preliminar: el barrido no debe esperar a toda la US de mail para liberar cupones y limpiar la cola.
- **D3. DDD del barrido** (aprobada): candidato por estado sin filtro temporal en SQL; dominio decide; guard optimista `rowcount == 1`; use case compartido con `_expire_if_due`. La decisión sigue siendo `is_payment_expired`; `expire_pending_payment` queda como primitiva de aplicación.
- **D4. RLS de sistema.** Migración que suma una política `app.current_role = 'system'` sobre `orders` (lectura + transición de vencimiento), con test en Postgres como `toscana_app` siguiendo el patrón de `test_rls_policies.py`. Número: el libre siguiente en `main` al implementar (verificar PRs abiertos; `0033` está reservada en docs por US-BAJA-01, no asignar a ciegas).
- **D5. Interruptor e intervalo.** Config en `backend/src/core/config.py`: barrido apagado por defecto en tests (`ENVIRONMENT=dev`/`prod` lo encienden solo si la flag está en `true`); intervalo default 300 s. Pendiente de OK de Gaspar solo si quiere otro default; la propuesta es la recomendada.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: este ODD | `odd/tasks/payment-expiry-sweep.md` | — | Archivo creado contra baseline `46696c02`; board en `proposed` (ver Log L2: pendiente por `kanvas.json` sucio y CLI ausente) | Status: DONE [creado 2026-12-27] |
| T1 | Use case compartido de vencimiento | `backend/src/domain/use_cases/expire_pending_payment.py` (nuevo), `backend/src/api/v1/orders/router.py` (`_expire_if_due` delega), tests unit | — | El retorno del cliente y el barrido llaman al mismo use case; `is_payment_expired` sigue siendo la única decisión; suite de dominio verde | Status: DONE [2026-12-27] |
| T2 | Migración RLS de sistema | `backend/migrations/0034_payment_expiry_sweep_rls.sql` (nuevo, número libre verificado), `backend/tests/integration/data/test_migration_0034.py` + test RLS Postgres | — | Política `'system'` sobre `orders`; test con `toscana_app` pasa; migración inmutable y portable (upgrade válido en SQLite y Postgres) | Status: DONE [2026-12-27] |
| T3 | Primitiva de candidatos + barrido | `backend/src/data/repositories/sql_order_repository.py` (lectura de candidatos por estado; `expire_pending_payment` sin cambios de regla), `backend/src/data/payment_expiry_sweep.py` (nuevo: loop con sesión propia, contexto `system`, log de expirados) | T1, T2 | Corrida sobre pedido `new`/`PENDING` > 24 h → `cancelled`/`FAILED` y cupón `uses - 1`; < 24 h / pagado / confirmado / cancelado intactos; segunda corrida no duplica; sin filtro de 24 h en SQL (grep) | Status: DONE |
| T4 | Lifespan + config | `backend/src/main.py` (arranca/apaga la tarea), `backend/src/core/config.py` (switch + intervalo), tests de integración | T3 | Con switch apagado no arranca; con switch encendido expira en corrida forzada; suite backend + e2e verdes | Status: DONE |

## Status

- Baseline de verificación: `origin/main` @ `46696c02` (2026-12-27).
- Orden de delivery: T0 → T1 → T2 → T3 → T4, un solo PR `feature/payment-expiry-sweep`, draft desde el primer commit.
- Pendiente explícito: registro en Kanvas (grupo CP, `proposed`). Bloqueado: `kanvas.json` con cambios sin commitear de AF-02/GS-05/GS-06 (no pisar) y CLI `.agents/skills/kanvas/kanvas.py` ausente en el checkout. Registrar apenas el board esté limpio, con `--as scrum-master`.

## Log

- L1 (2026-12-27): propuesta de product-analyst (barrido no-lazy, criterios draft 1–5) auditada contra `origin/main` @ `46696c02`. Confirmado: vencimiento solo lazy desde `POST`/`GET /orders/{id}/payment`; sin scheduler; cupón consumido al crear y liberado en `expire_pending_payment`.
- L2 (2026-12-27): OK de Gaspar a (1) ODD nuevo + T13 de US-MAIL-01 superseded y (2) patrón lifespan. ODD creado. Kanvas no registrado: `kanvas.json` modificado sin commitear (AF-02/GS-05/GS-06) y CLI ausente; pendiente explícito, sin pisar ese trabajo.
- L3 (2026-12-27): T1 DONE. Use case compartido `domain/use_cases/expire_pending_payment.py` (dominio decide vía `is_payment_expired`; el store solo aplica con guard optimista `rowcount == 1`); puerto `PaymentExpiryStore` en `domain/repositories.py`; `_expire_if_due` delega en el mismo use case que usará el barrido (T3). Tests unit 4/4 verdes (decide dominio, no vencido intacto, race perdida, pagado nunca).
- L4 (2026-12-27): T2 DONE. Migración `0034_payment_expiry_sweep_rls.sql`: políticas `policy_system_orders_select` (FOR SELECT) y `policy_system_orders_update` (FOR UPDATE, USING + WITH CHECK) para `toscana_app` con `app.current_role = 'system'`; solo SELECT+UPDATE (sin INSERT/DELETE ni FOR ALL). Número 0034 verificado libre (main llega a 0032; 0033 reservada US-BAJA-01, 0038 US-MAIL-01; sin colisión en PRs abiertos). Permissive policies OR-combinadas: scoping customer/admin de 0018 intacto (verificado empíricamente). Tests: `test_migration_0034.py` (sección portable + shape) y `test_rls_system_orders.py` (system lee todos, aplica transición, no INSERT/DELETE, scoping customer preservado) — 7/7 verdes. Fixture `rls_seed` resetea password de `toscana_app` (colisión con `test_migration_0027.py` en DB compartida).
- L5 (2026-12-27): T3+T4 DONE. T3: puerto `PaymentExpiryStore.list_payment_expiry_candidates` (filtro solo por estado: `new` + `PENDING` + `paid_at IS NULL`, cero predicado temporal — verificado por grep e inspección de fuente en test); `data/payment_expiry_sweep.py` nuevo con `run_payment_expiry_sweep` (sesión fresca por corrida, contexto RLS `system` en Postgres, reset en finally, log de expirados), `payment_expiry_sweep_loop` y `start_payment_expiry_sweep` (switch de config); el barrido usa el MISMO use case `ExpirePendingPayment` que el retorno del cliente (criterio 3 verificado: barrido + retorno expiran una sola vez, cupón liberado una vez). T4: `PAYMENT_EXPIRY_SWEEP_ENABLED` (default OFF) + `PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS` (default 300) en `Settings`; lifespan arranca la tarea solo con switch ON y la cancela al shutdown. Tests nuevos 13/13 (`test_payment_expiry_sweep.py` 7, `test_payment_expiry_sweep_lifespan.py` 6); regresión T1/T2/expiry/RLS 20/20. Pendiente de cierre resuelto: suite completa 3398 passed / 2 failed (los 2 de `test_order_window_api.py` timezone, preexistentes en baseline `46696c02`) y e2e 52/52 verde (exit 0).
