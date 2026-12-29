# F3 — Vencimiento de la preferencia de Mercado Pago alineado a las 24 h

Objetivo: que el link de pago deje de ser válido después de que el pedido se cancela por vencimiento. Backend únicamente, un solo PR. No absorbe US-CAN-01 S8 (mostrar "pago tardío"), que sigue siendo la red.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `CP-11` (`doing`). Branch: `feature/rsk-f3-preference-expiration` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f3-preference-expiration.md`.

## Estado actual (evidencia en origin/main)

- `backend/src/data/payments/mercadopago.py:94-118` (`create_payment`): crea la preferencia sin ningún campo de vencimiento (solo `auto_return` en l. 117). El link queda vivo indefinidamente.
- La cancelación por vencimiento es de 24 h: `PAYMENT_EXPIRY = 24 h` en `backend/src/domain/order.py:29` (decisión `is_payment_expired`, l. 237), aplicada por el barrido y el retorno del cliente.
- US-CAN-01 S8 cubre mostrar el caso de "pago después de cancelar" (`odd/tasks/us-can-01-*`), pero no lo previene. Este ODD lo previene; no se absorbe S8.
- Contrato verificado contra la documentación oficial de Mercado Pago (2026-12-29, no desde memoria):
  - Termino de preferencia: enviar `expires: true`, `expiration_date_from` y `expiration_date_to` (ISO 8601 con zona) al crear la preferencia. Fuente: developers.mercadopago.com.br/docs/checkout-pro-preferences/additional-settings/term-of-preference.md
  - `date_of_expiration`: solo personaliza la expiración para pagos en efectivo y Pix; MP advierte que el acreditamiento tarda hasta 2 horas laborables y recomienda una diferencia de al menos 3 días; un pago después de la expiración se reembolsa a la cuenta del pagador. Fuente: developers.mercadopago.com.br/docs/checkout-pro-preferences/additional-settings/expiration-date.md
  - Pregunta abierta para el implementador: ¿`expiration_date_to` también corta pagos en efectivo acreditados tarde, o solo `date_of_expiration` los cubre? La documentación no lo aclara de forma inequívoca para Checkout Pro: verificar en la referencia de la API (`create-preference`) y dejar el hallazgo en el Log antes de elegir.

## Specs

- **S1. Preferencia con vencimiento.** `create_payment` envía el termino de la preferencia con `expiration_date_to` igual al vencimiento del pedido (creación + 24 h, con el `now` que ya recibe el flujo) y `expiration_date_from` igual a la creación. Los campos y el formato salen de la documentación verificada arriba, no de memoria.
- **S2. Fuente única del plazo.** El plazo de 24 h sigue siendo `PAYMENT_EXPIRY` del dominio: el adaptador MP recibe la fecha calculada por la capa de aplicación/dominio, no calcula "24 h" por su cuenta (cero lógica de negocio en el adaptador).
- **S3. Pagos en efectivo.** Decidir con evidencia de la documentación si `date_of_expiration` debe enviarse además: si MP lo aplica solo a efectivo/Pix y con crédito hasta 2 h laborables, una expiración de 24 h con efectivo queda cubierta por el barrido y US-CAN-01 S8 como red. Registrar la decisión en el Log; no extender el plazo de 24 h de la spec para acomodar al efectivo sin OK de Gaspar.
- **S4. Sin cambio de contrato de la API.** `POST /orders/{id}/payment` sigue devolviendo `{reference, checkout_url}`; no se expone la fecha de vencimiento al cliente salvo que el implementador la documente en el brief de F1 (no lo hace: F1 ya está definido).
- **S5. Tests rojos primero.** Test unitario del adaptador con cliente HTTP falso: el payload incluye `expires: true` y `expiration_date_to` = creación **del pedido** + 24 h (no de la preferencia). Test de integración: pedido expirado no crea preferencia nueva (ya cubierto por el barrido; no duplicar).

## Decisiones

- **D1. Vencimiento en la preferencia, no solo en el barrido** (propuesta del informe). El barrido cancela el pedido, pero sin vencimiento en MP el link sigue pagable; ambos mecanismos se necesitan.
- **D2. Plazo: 24 h alineado al pedido** (aprobado por Gaspar, 2026-12-29). Límite conocido: un pago en efectivo puede acreditarse con el pedido ya cancelado; lo cubre US-CAN-01 S8.
- **D3. US-CAN-01 S8 queda como red** (aprobada por el handoff). No se absorbe ni se duplica su ODD.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f3-preference-expiration.md`, `odd/briefs/rsk-f3-preference-expiration.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `CP-11` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/unit/data/test_mercadopago_provider.py` (o el archivo de tests del adaptador vigente) | — | Sin tocar producción: el payload de la preferencia incluye `expires: true` y `expiration_date_to` = creación **del pedido** + 24 h (no de la preferencia) | Status: OPEN |
| T2 | Backend: termino en la preferencia | `backend/src/data/payments/mercadopago.py`, y solo si hace falta la firma de `CheckoutProvider` / el llamador en `backend/src/api/v1/orders/router.py` (orquestación, sin negocio) | T1 | T1 verde; suite backend verde; sin lógica de negocio en el adaptador ni en el router | Status: OPEN |
| T3 | Log de la decisión de efectivo | `odd/tasks/rsk-f3-preference-expiration.md` (Log) | T2 | Decisión de S3 registrada con la fuente de la documentación consultada | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f3-preference-expiration`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Orden: F1 (CP-08) → F2 (CP-09, CP-10) → F3 (CP-11), porque las tres tocan `mercadopago.py` y/o `orders/router.py`. F4, F5 y F6 corren en paralelo.

## Log

- L1 (2026-12-29): hallazgo auditado: sin campo de vencimiento en `mercadopago.py:94-118`; plazo de 24 h en `order.py:29`. Documentación oficial de MP consultada: termino (`expires`/`expiration_date_from`/`expiration_date_to`) y `date_of_expiration` solo para efectivo/Pix con crédito hasta 2 h laborables. ODD y brief creados; Kanvas `CP-11` en `doing`.
- L2 (2026-12-29, revisión de Hermesito): El vencimiento se cuenta desde la creación del pedido: contado desde la preferencia, un pago iniciado a la hora 23 dejaría el link vivo casi un día después de cancelar.
