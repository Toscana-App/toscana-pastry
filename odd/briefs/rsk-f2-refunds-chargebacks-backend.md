# Brief — F2 backend: refunded y charged_back visibles, sin revertir `paid`

Goal: el webhook de MP ya no colapsa `refunded`/`charged_back` en `failed`; el pedido muestra el estado nuevo y la dueña es alertada sin revertir `paid`. 1 PR (backend + ADR), draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `CP-09` (`doing`). ODD: `odd/tasks/rsk-f2-refunds-chargebacks.md`. Branch: `feature/rsk-f2-refunds-backend` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f2-refunds-chargebacks.md` (S1–S5, D1–D4).
- `backend/src/data/payments/mercadopago.py:50-59` (`_STATUS_MAP`), `backend/src/domain/payment_states.py:63-74` (`ApprovedState` terminal), `backend/src/domain/use_cases/apply_payment_event.py:40-47` (desde `approved` solo se registra el evento), `backend/src/data/models.py:802` (`payment_status`), `docs/specs/p06_orders.md:65` y `:76` (la spec ya lo pide).

## Scope

1. Tests primero (rojos): evento `refunded` desde `approved` → `payment_status == "refunded"`, `paid_at` intacto, evento registrado; `charged_back` distinto de `refunded` y de `failed`; reintento del mismo evento → idempotente (sin doble evento ni cambio de estado).
2. `payment_states.py`: transición desde `approved` a los estados nuevos; `paid` monótono. Cero lógica de negocio en SQL: el repo sigue siendo primitivas.
3. `mercadopago.py`: `_STATUS_MAP` deja de mapear `refunded`/`charged_back` a `failed`.
4. Verificar si `_PaymentStatusColumn` (models.py:802) tiene CHECK en migraciones (`grep -rn 'CHECK.*payment_status' backend/migrations/`): si lo tiene, migración nueva con el valor `refunded` (número libre verificado en `main` y en PRs abiertos); si no, sin migración.
5. Alerta: evento visible en el pedido. Solo usar el outbox de US-MAIL-01 si ya está en `main` al implementar (leer `main` y dejarlo en el Log); si no, no crear outbox.
6. ADR: `docs/adr/0010-provider-status-is-authoritative.md` (verificar número libre).

## Do NOT

- No revertir `paid`/`paid_at`.
- No absorber la diferencia de monto/moneda (`backend/src/api/v1/webhooks/router.py:89-102`): es `CP-12` (`proposed`).
- No tocar el flujo de inicio de pago (`initiate_payment`): eso es F1/CP-08; este PR va después de F1.
- En `p06_orders.md` tocar solo RF-P6-12 y las transiciones: el enum actual es `{pending, approved, rejected, failed}` y faltan `refunded` y `charged_back`.

## Gates

```bash
cd backend && uv run pytest -q tests/unit/domain/ tests/integration/api/test_webhooks_mercadopago.py
cd backend && uv run pytest -q
git diff --stat   # solo backend + docs/adr/ + p06_orders.md
```

Expected: suite verde; el frontend no se toca en este PR.
