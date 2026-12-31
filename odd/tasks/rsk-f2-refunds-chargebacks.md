# F2 — Reembolsos y contracargos visibles, sin revertir `paid`

Objetivo: que un reembolso o contracargo de Mercado Pago deje de pasar en silencio: el pedido muestra el estado nuevo y la dueña es alertada, sin revertir la marca de pagado. Backend primero (CP-09), frontend después (CP-10): dos PRs, un ODD. Incluye ADR 0010 (el estado del proveedor manda).
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `CP-09` (backend, `doing`), `CP-10` (frontend, `doing`, solo después de CP-09).
Briefs: `odd/briefs/rsk-f2-refunds-chargebacks-backend.md`, `odd/briefs/rsk-f2-refunds-chargebacks-frontend.md`.

## Estado actual (evidencia en origin/main)

- `backend/src/data/payments/mercadopago.py:50-59` (`_STATUS_MAP`): `refunded` → `failed` y `charged_back` → `failed`. La información se pierde en el mapeo.
- `backend/src/domain/payment_states.py:63-74` (`ApprovedState`): sin transiciones; `approved` es terminal y `paid` es monótono (docstring l. 4-7). `backend/src/domain/use_cases/apply_payment_event.py:40-47`: desde `approved`, el evento solo se registra — el pedido sigue mostrando "pagado" y nadie avisa.
- La spec ya lo pide: `docs/specs/p06_orders.md:65` (`approved → refunded`, alerta a la dueña, sin revertir `paid`) y l. 76. No es una spec nueva: es deuda de implementación.
- Persistencia: `backend/src/data/models.py:802` `payment_status = Column(_PaymentStatusColumn(), nullable=True)`. Verificar al implementar si `_PaymentStatusColumn` es `String(20)` sin CHECK (grep en `backend/migrations/`): si lo hay, una migración nueva con el valor `refunded` (número libre verificado en `main`, con colisión 0020–0022 conocida: quien mergee después renumera). Si no lo hay, no se necesita migración.
- Diferencia de monto/moneda al aprobar: `backend/src/api/v1/webhooks/router.py:89-102` solo `logger.error` y devuelve 200. Queda fuera de este PR: es la tarea `CP-12` (propuesta), recomendación registrada en el board. Si el implementador la encuentra trivial, no la absorbe sin OK de Gaspar: toca el mismo webhook.
- Alerta a la dueña: sin US-MAIL-01 mergeada, la alerta se escribe como evento visible en el pedido (mismo mecanismo que ya registra eventos) y no se crea un outbox nuevo. Si US-MAIL-01 está en `main` al implementar, la alerta se emite por su outbox; decidirlo al leer `main` y dejarlo en el Log.

## Specs

- **S1. Estados nuevos.** `refunded` y `charged_back` son valores de `payment_status` distintos de `failed`, con transición desde `approved` (y desde `pending`/`rejected`/`failed` solo si el proveedor así lo reporta; en el dominio, desde cualquier estado no terminal y desde `approved` para estos dos).
- **S2. `paid` no se revierte.** Un reembolso o contracargo no limpia `paid_at` ni marca el pedido como no pagado. La spec (`p06_orders.md:65`) lo exige y es coherente con `paid` monótono.
- **S3. Distinguir contracargo de reembolso.** `charged_back` lleva plazo de respuesta (el proveedor puede revertir el cargo): el evento lo registra y el admin lo ve como caso abierto, no como cierre. El frontend lo muestra con un texto distinto del reembolso.
- **S4. Evento y alerta.** Cada `refunded`/`charged_back` queda como evento del pedido (visible en admin y detalle) y dispara la alerta a la dueña (S2 del Estado actual: evento visible; outbox solo si US-MAIL-01 está en `main`).
- **S5. Idempotencia del webhook.** Un reintento del mismo evento de MP no duplica eventos ni cambia el estado dos veces (el guard de transición existente en el dominio es la defensa; testearlo).
- **S6. Frontend (CP-10).** Badge/etiqueta de `refunded` y `charged_back` en admin y detalle de pedido, sin revertir la marca "pagado"; textos en español; si el cambio altera una pantalla sincronizada en `odd/elyx/design/sync.json`, actualizar la `.elyx` y hacer `design_sync.py stamp`.

## Decisiones

- **D1. `refunded` y `charged_back` como valores nuevos de `payment_status`** (propuesta del informe, alineada con la spec). Alternativa descartada: un campo paralelo `refund_status` — duplica la máquina de estados y deja el webhook con dos fuentes de verdad.
- **D2. Diferencia de monto/moneda fuera de este PR** (tarea `CP-12`, `proposed`). Pendiente de OK de Gaspar si quiere absorberla: recomendación es no.
- **D3. ADR 0010 en el PR backend** (`docs/adr/0010-provider-status-is-authoritative.md`): qué estados del proveedor manda y qué pasa con `paid`. Verificar número libre en `main` al implementar.
- **D4. Orden: CP-09 (backend) antes que CP-10 (frontend)**. CP-10 no arranca contra un contrato de estados que aún no existe en `main`.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + briefs | `odd/tasks/rsk-f2-refunds-chargebacks.md`, `odd/briefs/rsk-f2-refunds-chargebacks-*.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `CP-09`/`CP-10` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/unit/domain/` + integración de webhook | — | Sin tocar producción: evento `refunded` desde `approved` → estado `refunded`, `paid_at` intacto, evento registrado; `charged_back` distinto; reintento idempotente | Status: OPEN |
| T2 | Backend: estados + mapeo + eventos | `backend/src/domain/payment_states.py`, `backend/src/data/payments/mercadopago.py`, `backend/src/domain/use_cases/apply_payment_event.py`, migración si hace falta (verificar CHECK) | T1 | T1 verde; suite backend verde; sin lógica de negocio en SQL | Status: OPEN |
| T3 | Frontend: badges | `frontend/src/types/orders.ts`, componentes de admin y detalle de pedido | T2 | `refunded`/`charged_back` visibles con textos en español; tests de frontend verdes; Elyx si aplica | Status: OPEN |
| T4 | Docs: ADR 0010 | `docs/adr/0010-provider-status-is-authoritative.md` | T2 | ADR con Alternativas; RF-P6-12 incluye `refunded` y `charged_back` | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: PR backend `feature/rsk-f2-refunds-backend` (T1, T2, T4) y luego PR frontend `feature/rsk-f2-refunds-frontend` (T3), ambos draft desde el primer commit. No mergear sin OK de Gaspar.
- Orden entre F1/F2/F3: F1 (CP-08) → F2 (CP-09, CP-10) → F3 (CP-11). F4, F5 y F6 corren en paralelo.

## Log

- L1 (2026-12-29): hallazgo auditado: mapeo a `failed` en `mercadopago.py:58-59`, `ApprovedState` terminal en `payment_states.py:63-74` y la spec ya pide `refunded` + alerta (`p06_orders.md:65`). ODD y briefs creados; Kanvas `CP-09`/`CP-10` en `doing`.
- L2 (2026-12-29, revisión de Hermesito): `_PaymentStatusColumn` es `String(20)` y ninguna migración del repo menciona `payment_status`: no hay CHECK versionado, así que no se espera migración (confirmar contra la base real antes del deploy). RF-P6-12 no contempla los estados nuevos: se actualiza en el PR backend.
