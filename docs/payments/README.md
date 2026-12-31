# Cobros y facturación

Requerimientos en [p11](../specs/p11_portal_checkout.md) y [p13](../specs/p13_invoicing.md).

## Dos máquinas de estado

El pedido y su pago avanzan por separado. Cada una tiene un único dueño en el dominio.

```mermaid
stateDiagram-v2
  direction LR
  new --> confirmed
  confirmed --> preparing
  preparing --> pending_delivery
  pending_delivery --> delivered
  new --> cancelled
  confirmed --> cancelled
  preparing --> cancelled
```

- **Pedido** (`backend/src/domain/order_states.py`): confirmar descuenta stock; cancelar lo devuelve si ya se había descontado.
- **Pago** (`backend/src/domain/payment_states.py`): `pending` puede pasar a `approved`, `rejected` o `failed`. Un intento
  rechazado o fallido todavía puede aprobarse. `approved` es final.

## Mercado Pago

1. El portal crea el pedido y pide el pago, ambos con `Idempotency-Key`.
2. El cliente paga en Mercado Pago. Volver a la tienda no confirma nada.
3. El webhook verifica la firma, **consulta el pago al proveedor** y recién ahí actúa: el aviso no es la fuente del dato.
4. Se comparan monto y moneda con el pedido. Si no coinciden, no se marca como pagado; hoy ese caso solo queda en el log.
5. `ApplyPaymentEvent` decide la transición. Un evento repetido no tiene efecto.

Un pedido con pago pendiente vence a las 24 horas. El cálculo está en `is_payment_expired` y lo usan tanto el regreso del
cliente como la tarea periódica.

El código de respuesta del webhook decide si Mercado Pago vuelve a avisar: un fallo nuestro o del proveedor responde error
para que reintente; un aviso ajeno o ya aplicado responde 200.

## Transferencia y efectivo

- **Transferencia**: el cliente sube un comprobante y el admin lo confirma o rechaza. El archivo se valida por contenido,
  no por nombre ni tipo declarado.
- **Efectivo**: lo marca el admin.

## Facturas ARCA

- Se emite Factura C desde un pedido. El importe es siempre el del pedido, nunca uno enviado por el cliente.
- Una factura por pedido, garantizada por la base.
- **Emitir no se reintenta a ciegas.** Si ARCA no responde, el comprobante puede existir: primero se consulta el número y
  se concilia. Solo se reintenta cuando el pedido no llegó a salir.
- Sin ARCA configurado el resto de la app funciona y facturar responde 503.

## Lineamientos

- El dominio no conoce al proveedor: habla con `checkout_provider.py` y con `AfipClient`.
- Ningún evento de dinero nuevo termina solo en un log: tiene que quedar registrado y visible para el admin.
- Un cambio acá se prueba con duplicados, eventos fuera de orden, monto distinto, firma inválida y proveedor caído, y con
  la suite `backend/e2e/`, que hoy no corre en CI.
