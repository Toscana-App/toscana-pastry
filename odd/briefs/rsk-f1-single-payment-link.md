# Brief — F1: un link de pago vigente por pedido

Goal: el cliente puede retomar o reintentar el pago MP de su pedido; el backend devuelve el link vigente sea cual sea la `Idempotency-Key`. 1 task = 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `CP-08` (`doing`). ODD: `odd/tasks/rsk-f1-single-payment-link.md`. Branch: `feature/rsk-f1-single-payment-link` desde `origin/main` @ `1580bf7a`.

## Sources (leer antes de tocar código)

- ODD: `odd/tasks/rsk-f1-single-payment-link.md` (Specs S1–S6, Decisiones D1–D4).
- Backend: `backend/src/api/v1/orders/router.py:245-318` (`initiate_payment`), `backend/src/domain/payment_states.py:77-101` (rejected/failed → approved ya permitido), `backend/src/data/repositories/sql_order_repository.py` (primitivas de pago).
- Frontend: `frontend/src/components/checkout/PaymentCard.tsx:57-59`, `frontend/src/components/orders/MyOrdersPage.tsx:137-138` (key nueva por intento).
- Spec a actualizar: `docs/specs/p06_orders.md:53` (RF-P6-13). ADR: `docs/adr/0009-single-payment-link-per-order.md` (nuevo; verificar número libre en `main`).

## Scope (por archivo)

1. Tests primero (rojos, vistos): en `backend/tests/integration/api/test_orders_payment_api.py` — (a) segundo intento con key distinta sobre `PENDING` → 200 con el mismo `checkout_url`; (b) `rejected`/`failed` → 200 con el mismo link, no 422 y sin crear otra preferencia; (c) `PENDING` sin intento guardado: claim reciente → 409, claim vencido → un solo link nuevo; (d) dos inicios simultáneos → una sola llamada al proveedor; (f) link guardado + pedido cancelado → 409 `order_not_payable`; (e) `paid` → 422 sigue.
2. Backend: `initiate_payment` devuelve el intento vigente por pedido (no por key) mientras sea `new` y sin pagar; el que pierde el `claim` relee el intento guardado y nunca crea otro. La hora del claim se persiste (migración) y el dominio decide si venció (S2 del ODD). Solo orquestación: cero lógica de negocio en SQL y en el router (la decisión de estado ya vive en `payment_states.py`).
3. Frontend: usar el `checkout_url` que responda el backend; no depender de una key estable ni cachearla.
4. Docs: RF-P6-13 + ADR 0009.

## Work order

T1 tests → T2 backend → T3 frontend → T4 docs. No tocar `mercadopago.py` salvo que el claim lo exija (F3 toca ese archivo; este PR no).

## Do NOT

- No inventar un campo de expiración (eso es F3/CP-11).
- No eliminar los tests que fijan el 409/422 sin reemplazarlos por los nuevos casos.
- No cambiar `PAYMENT_EXPIRY` ni el barrido.
- Si `frontend/src/components/checkout/PaymentCard.tsx` o `MyOrdersPage.tsx` alteran UI sincronizada: actualizar la `.elyx` y `design_sync.py stamp` en el mismo PR.

## Gates (exactos)

```bash
cd backend && uv run pytest -q tests/integration/api/test_orders_payment_api.py
cd backend && uv run pytest -q
cd frontend && npx eslint src && npx tsc --noEmit && npm test
git diff --stat   # solo los archivos de Scope
```

Expected: suite de backend y de frontend verdes; el diff no incluye `kanvas.json`.
