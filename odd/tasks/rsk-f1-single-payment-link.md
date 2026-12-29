# F1 — Un link de pago vigente por pedido (resumir / reintentar)

Objetivo: que el cliente pueda retomar o reintentar el pago de Mercado Pago de su pedido sin que el backend lo bloquee por una `Idempotency-Key` distinta. Backend + frontend, un solo PR. Incluye ADR 0009 (un link vigente por pedido) y la actualización de RF-P6-13, aprobada por Gaspar el 2026-12-29.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno (`git log 1580bf7a..origin/main` vacío).
Kanvas: `CP-08` (`doing`). Branch: `feature/rsk-f1-single-payment-link` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f1-single-payment-link.md`.

## Estado actual (evidencia en origin/main)

- Frontend: `frontend/src/components/checkout/PaymentCard.tsx:57-59` y `frontend/src/components/orders/MyOrdersPage.tsx:137-138` generan una `Idempotency-Key` nueva (`crypto.randomUUID()`) en cada intento.
- Backend `initiate_payment` (`backend/src/api/v1/orders/router.py:245-318`): devuelve el link guardado solo si la key coincide (`get_payment_attempt(order.id, idempotency_key)`, l. 256-260). Con otra key: `422 payment_finalized` si `paid` o `payment_status` en `_FINAL_PAYMENT_STATUSES` (l. 274-278), `409 payment_in_progress` si `PENDING` (l. 279-283), y lo mismo tras perder el `claim_payment_pending` (l. 285-297). Es decir: pending → 409 para siempre; rejected/failed → 422 para siempre, aunque `backend/src/domain/payment_states.py:77-90` (`RejectedState`) y `91-101` (`FailedState`) permiten volver a `approved`.
- La transición de negocio ya está modelada; lo que falta es que la API no la bloquee. Los tests de backend fijan el 409/422 actual (revisar `backend/tests/integration/api/test_orders_payment.py` al implementar; actualizar los que afirman el bloqueo, no borrarlos sin reemplazo).
- `docs/specs/p06_orders.md:53` (RF-P6-13) fija el comportamiento actual: actualizarlo en este mismo PR.

## Specs

- **S1. Link vigente por pedido.** Mientras el pedido siga `new` y sin pagar (`paid == False`), cualquier `POST /orders/{id}/payment` devuelve el link guardado del intento vigente, sea cual sea la `Idempotency-Key` recibida. La key deja de ser la identidad del intento: identifica solo la operación HTTP.
- **S2. Claim sin link guardado.** Si `payment_status == PENDING` pero no hay intento guardado (el `claim_payment_pending` se ganó y el proceso murió antes de `save_payment_attempt`), el endpoint crea un link nuevo en vez de 409: el `claim` es reclamable por el mismo pedido (no hay otro dueño posible: un solo pedido por claim).
- **S3. Concurrencia.** Dos inicios simultáneos del primer intento producen un único link: el que pierda el `claim` relee el intento guardado (espera/reintento acotado en la capa de aplicación, no en SQL) y devuelve el mismo `checkout_url`. Sin lógica de negocio en SQL: el repo sigue exponiendo primitivas (`claim_payment_pending`, `get_payment_attempt`, `save_payment_attempt`, `release_payment_pending`).
- **S4. Terminal real.** `paid` o pedido fuera de `new` sigue respondiendo `422 payment_finalized` / `409 order_not_payable` (l. 262-272). `rejected`/`failed` ya no bloquean: caen en el flujo de creación de un nuevo intento.
- **S5. Link vencido.** Si el intento guardado tiene una expiración conocida y venció (la expiración de preferencia es F3, CP-11, aún no implementada), este PR no puede distinguirla: la regla es que un intento `PENDING` sin link guardado se recrea (S2) y un link guardado se devuelve. Si F3 se mergea primero, la decisión de "link vencido" se toma en el dominio usando la expiración persistida, no en el router. No inventar un campo de expiración en este PR.
- **S6. Frontend.** `PaymentCard` y `MyOrdersPage` dejan de depender de que la key sea estable: usan el `checkout_url` que responda el backend. No se cachea la key en `localStorage`/`sessionStorage` (sin datos personales; la sesión no lo necesita).

## Decisiones

- **D1. Identidad por pedido, no por key** (propuesta del informe, aprobada por Gaspar pidiendo F1 en `doing` 2026-12-29). Alternativa descartada: key estable en el cliente — frágil ante limpieza de storage y sigue bloqueando tras un claim huérfano.
- **D2. RF-P6-13 se actualiza en el mismo PR** (aprobada implícitamente por el pedido de F1; la spec cambia porque la propuesta la contradice y Gaspar pidió F1 hecho). Si Hermesito lo objeta, detener y reportar la contradicción antes de mergear.
- **D3. ADR 0009 en este PR** (`docs/adr/0009-single-payment-link-per-order.md`): formato con Alternativas. Pendiente de OK de Gaspar: si quiere el número reservado en vez de asignado al mergear (colisión posible con ramas paralelas: verificar `docs/adr/` en `main` al implementar).
- **D4. Qué pasa si F2 (CP-09) cambia `_FINAL_PAYMENT_STATUSES`**: orden fijo F1 → F2 → F3. F2 no toca el flujo de inicio de pago salvo el set final; si lo toca, F2 se rebasea sobre F1.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f1-single-payment-link.md`, `odd/briefs/rsk-f1-single-payment-link.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `CP-08` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/integration/api/test_orders_payment.py` (nuevos casos) | — | Sin tocar producción: intento 2 con key distinta sobre pending → 200 con el mismo link; rejected → crea nuevo intento; claim sin link guardado → crea link; doble inicio concurrente → un solo link; `paid` → 422 | Status: OPEN |
| T2 | Backend: link vigente por pedido | `backend/src/api/v1/orders/router.py` (`initiate_payment`, solo orquestación), `backend/src/data/repositories/sql_order_repository.py` (solo primitivas de lectura/claim si faltan) | T1 | Los tests de T1 pasan; sin lógica de negocio en SQL; suite backend verde | Status: OPEN |
| T3 | Frontend: usar el link del backend | `frontend/src/components/checkout/PaymentCard.tsx`, `frontend/src/components/orders/MyOrdersPage.tsx` | T2 | No se asume key estable; el link devuelto se usa; tests de frontend verdes | Status: OPEN |
| T4 | Docs: RF-P6-13 + ADR 0009 | `docs/specs/p06_orders.md:53`, `docs/adr/0009-single-payment-link-per-order.md` | T2 | La spec refleja S1–S4; ADR con Alternativas | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Orden de delivery: T0 → T1 → T2 → T3 → T4, un PR `feature/rsk-f1-single-payment-link`, draft desde el primer commit. No mergear sin OK de Gaspar (toca `router.py` y spec).
- Parallelismo: F1 bloquea F2 y F3 (mismos archivos de pago). F4 (GS-14), F5 (CAL-08) y F6 (GS-15) corren en paralelo sin conflicto.
- Elyx: `frontend/src/components/checkout/PaymentCard.tsx` y `MyOrdersPage.tsx` están en `odd/elyx/design/sync.json`; si el cambio altera la UI, actualizar la `.elyx` correspondiente y `design_sync.py stamp` en el mismo PR.

## Log

- L1 (2026-12-29): hallazgo auditado contra `origin/main` @ `1580bf7a`: 409/422 confirmados en `router.py:274-297` y la generación de key nueva en el frontend; la máquina de estados ya permite `rejected/failed → approved`. ODD y brief creados; Kanvas `CP-08` en `doing`.
