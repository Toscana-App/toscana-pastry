# F1 — Un link de pago vigente por pedido (resumir / reintentar)

Objetivo: que el cliente pueda retomar o reintentar el pago de Mercado Pago de su pedido sin que el backend lo bloquee por una `Idempotency-Key` distinta. Backend + frontend, un solo PR. Incluye ADR 0009 (un link vigente por pedido) y la actualización de RF-P6-13, aprobada por Gaspar el 2026-12-29.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno (`git log 1580bf7a..origin/main` vacío).
Kanvas: `CP-08` (`doing`). Branch: `feature/rsk-f1-single-payment-link` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f1-single-payment-link.md`.

## Estado actual (evidencia en origin/main)

- Frontend: `frontend/src/components/checkout/PaymentCard.tsx:57-59` y `frontend/src/components/orders/MyOrdersPage.tsx:137-138` generan una `Idempotency-Key` nueva (`crypto.randomUUID()`) en cada intento.
- Backend `initiate_payment` (`backend/src/api/v1/orders/router.py:245-318`): devuelve el link guardado solo si la key coincide (`get_payment_attempt(order.id, idempotency_key)`, l. 256-260). Con otra key: `422 payment_finalized` si `paid` o `payment_status` en `_FINAL_PAYMENT_STATUSES` (l. 274-278), `409 payment_in_progress` si `PENDING` (l. 279-283), y lo mismo tras perder el `claim_payment_pending` (l. 285-297). Es decir: pending → 409 para siempre; rejected/failed → 422 para siempre, aunque `backend/src/domain/payment_states.py:77-90` (`RejectedState`) y `91-101` (`FailedState`) permiten volver a `approved`.
- La transición de negocio ya está modelada; lo que falta es que la API no la bloquee. Los tests de backend fijan el 409/422 actual (revisar `backend/tests/integration/api/test_orders_payment_api.py` al implementar; actualizar los que afirman el bloqueo, no borrarlos sin reemplazo).
- `docs/specs/p06_orders.md:53` (RF-P6-13) fija el comportamiento actual: actualizarlo en este mismo PR.

## Specs

- **S1. Link vigente por pedido.** Mientras el pedido siga `new` y sin pagar (`paid == False`), cualquier `POST /orders/{id}/payment` devuelve el link guardado del intento vigente, sea cual sea la `Idempotency-Key` recibida. La key deja de ser la identidad del intento: identifica solo la operación HTTP.
- **S2. Claim sin link guardado.** `PENDING` sin intento guardado tiene dos causas indistinguibles hoy: otro request está creando el link en este momento, o el proceso murió antes de `save_payment_attempt`. Recrear de inmediato generaría dos links pagables y contradice S3. El claim solo se retoma cuando es más viejo que un umbral mayor al timeout HTTP del proveedor; lo decide el dominio. Requiere persistir la hora del claim (`claim_payment_pending` solo cambia `payment_status`), con su migración, y que la toma sea atómica (un solo ganador). Antes del umbral: 409 `payment_in_progress`.
- **S3. Concurrencia.** Dos inicios simultáneos producen un único link: el que pierde el claim relee el intento guardado con espera acotada y, si todavía no existe, responde 409 `payment_in_progress` (reintentable). Nunca crea un segundo link. Primitiva nueva: leer el intento por `order_id`; si hay varios históricos, la elección es determinística y se documenta. Sin lógica de negocio en SQL.
- **S4. Terminal real.** `paid` o `approved` → 422 `payment_finalized`; pedido fuera de `new` → 409 `order_not_payable`, también si existe un link guardado (hoy el link se devuelve antes de esos controles). `rejected`/`failed` ya no bloquean: devuelven **el mismo link guardado** (S1). No se crea otra preferencia: dos links vivos permiten pagar dos veces. Verificar en la documentación oficial de Mercado Pago que una preferencia admite otro pago tras un rechazo y citar la fuente en el Log; si no lo admite, detenerse y reportar.
- **S5. Link vencido.** Si el intento guardado tiene una expiración conocida y venció (la expiración de preferencia es F3, CP-11, aún no implementada), este PR no puede distinguirla: la regla es que un intento `PENDING` sin link guardado se recrea (S2) y un link guardado se devuelve. Si F3 se mergea primero, la decisión de "link vencido" se toma en el dominio usando la expiración persistida, no en el router. No inventar un campo de expiración en este PR.
- **S6. Frontend.** `PaymentCard` y `MyOrdersPage` dejan de depender de que la key sea estable: usan el `checkout_url` que responda el backend. No se cachea la key en `localStorage`/`sessionStorage` (sin datos personales; la sesión no lo necesita).

## Decisiones

- **D1. Identidad por pedido, no por key** (propuesta del informe, aprobada por Gaspar pidiendo F1 en `doing` 2026-12-29). Alternativa descartada: key estable en el cliente — frágil ante limpieza de storage y sigue bloqueando tras un claim huérfano.
- **D2. RF-P6-13 se actualiza en el mismo PR** (aprobada implícitamente por el pedido de F1; la spec cambia porque la propuesta la contradice y Gaspar pidió F1 hecho). Si Hermesito lo objeta, detener y reportar la contradicción antes de mergear.
- **D3. ADR 0009 en este PR** (`docs/adr/0009-single-payment-link-per-order.md`): formato con Alternativas. Usar el próximo número libre en `main` y en PRs abiertos al implementar.
- **D4. Qué pasa si F2 (CP-09) cambia `_FINAL_PAYMENT_STATUSES`**: orden fijo F1 → F2 → F3. F2 no toca el flujo de inicio de pago salvo el set final; si lo toca, F2 se rebasea sobre F1.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f1-single-payment-link.md`, `odd/briefs/rsk-f1-single-payment-link.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `CP-08` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/integration/api/test_orders_payment_api.py` (nuevos casos) | — | Sin tocar producción: intento 2 con key distinta sobre pending → 200 con el mismo link; rejected/failed → mismo link; claim reciente sin link → 409; claim vencido sin link → un solo link nuevo; doble inicio concurrente → una sola llamada al proveedor; link guardado + pedido cancelado → 409; `paid` → 422 | Status: OPEN |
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
- L2 (2026-12-29, revisión de Hermesito): S1 y el brief se contradecían en `rejected`/`failed` (mismo link vs. intento nuevo): queda el mismo link. S2 permitía dos links con un request en curso: ahora exige antigüedad del claim. Corregido el nombre del archivo de tests.
