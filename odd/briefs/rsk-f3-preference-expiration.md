# Brief — F3: vencimiento de la preferencia MP alineado a las 24 h

Goal: la preferencia de Checkout Pro vence cuando el pedido vence (24 h), para que el link no siga pagable tras la cancelación. Backend únicamente, 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `CP-11` (`doing`). ODD: `odd/tasks/rsk-f3-preference-expiration.md`. Branch: `feature/rsk-f3-preference-expiration` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f3-preference-expiration.md` (S1–S5, D1–D3).
- `backend/src/data/payments/mercadopago.py:94-118` (`create_payment` sin vencimiento), `backend/src/domain/order.py:29` (`PAYMENT_EXPIRY = 24 h`), `backend/src/api/v1/orders/router.py:299-303` (llamador).
- Documentación oficial de MP (verificada 2026-12-29): termino de preferencia `expires: true`, `expiration_date_from`, `expiration_date_to` (ISO 8601 con zona); `date_of_expiration` solo para pagos en efectivo y Pix (crédito hasta 2 h laborables, recomienda ≥ 3 días). Verificar en la referencia de `create-preference` si `expiration_date_to` corta también efectivo acreditado tarde y registrar la decisión en el Log.

## Scope

1. Tests primero (rojos): con cliente HTTP falso, el payload de la preferencia incluye `expires: true` y `expiration_date_to` = creación **del pedido** + 24 h (no de la preferencia); `expiration_date_from` = creación.
2. `mercadopago.py`: enviar el termino. La fecha la calcula la capa de aplicación/dominio (usa `PAYMENT_EXPIRY`); el adaptador no calcula "24 h" por su cuenta. Si la firma de `CheckoutProvider` necesita la fecha, cambiarla en el puerto y en el llamador (solo orquestación).
3. No cambiar el plazo de 24 h ni la respuesta de `POST /orders/{id}/payment`.

## Do NOT

- No tomar nombres de campos de memoria: si la referencia de la API difiere de lo citado en el ODD, la referencia gana y se registra en el Log.
- No absorber US-CAN-01 S8 ni extender el plazo para acomodar efectivo sin OK de Gaspar.
- No tocar el flujo de inicio (F1/CP-08) ni los estados (F2/CP-09): este PR va después de ambos.

## Gates

```bash
cd backend && uv run pytest -q tests/unit/data/
cd backend && uv run pytest -q
git diff --stat   # solo backend + Log del ODD
```

Expected: suite verde; el payload de la preferencia incluye el termino.
