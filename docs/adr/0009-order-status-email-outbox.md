# Avisos de estado del pedido con outbox y despachador dentro de la API

- Estado: Propuesta
- Propuesta: 2027-01-01
- Decisor: Gaspar Spalla (product owner). Decisión 1 de la arquitectura de US-3 (26/12), aprobada con "Sí, como recomendás" el 1/1/2027; la confirmación del ADR queda en el PR.

## Contexto

US-MAIL-01 manda un mail cuando cambia el estado de un pedido. El cambio lo
hacen cuatro caminos (PATCH del admin, confirmar el comprobante, la
cancelación del cliente y el vencimiento de 24 h sin pago) y el mail no se
puede perder si Resend está caído ni salir dos veces si el mismo cambio se
procesa dos veces. La API corre como un solo proceso con Postgres; no hay
cola ni worker aparte. Las reglas de FastAPI prohíben `BackgroundTasks` para
lo que no se puede perder, y la RLS de `orders` (0018) no deja ver filas a un
proceso sin usuario.

## Decisión

- Outbox: cada cambio de estado escribe una fila en `order_notifications`
  (0039) en el mismo commit. La clave única `(order_id, event)` hace que el
  mismo cambio procesado dos veces deje una sola fila (`ON CONFLICT DO NOTHING`).
  Si el cambio hace rollback, la fila tampoco queda.
- Despachador: una tarea del lifespan (`data/order_notification_dispatcher.py`),
  encendida con `ORDER_EMAILS_ENABLED`, corre cada `ORDER_EMAILS_INTERVAL_SECONDS`
  (60 por defecto). Toma hasta 50 filas vencidas con `FOR UPDATE SKIP LOCKED`,
  suma el intento y corre `next_attempt_at` 5 minutos (lease) en una transacción
  corta; manda sin lock y marca `sent`, `skipped` o el reintento.
- Reintentos: espera de 1, 2, 4, 8 y 16 minutos; al sexto intento fallido la
  fila queda `failed` con el último error (sin datos del cliente). Cualquier
  error de una fila, no solo el de Resend, cuenta como intento y no frena el
  resto del lote. Una fila que quedó tomada en su último intento pasa a `failed`.
- Filas viejas: lo encolado hace más de un día queda `skipped` sin mandarse, así
  prender `ORDER_EMAILS_ENABLED` no manda avisos de pedidos de semanas atrás.
- Idempotencia: la misma clave `order-status:{order}:{evento}` va a Resend como
  `Idempotency-Key`, así un envío que murió después de mandar y se retoma al
  vencer el lease no llega dos veces. El cuerpo es el mismo en cada intento (el
  token de baja sale de la hora en que se encoló la fila), y si Resend responde
  409 `invalid_idempotent_request` la fila queda `sent`.
- Destinatario y preferencia se leen al despachar: apagar los avisos frena lo
  que está en cola, y un pedido sin usuario del portal (cliente cargado por el
  admin) queda `skipped`.
- RLS: el despachador usa su propia sesión con `app.current_role = 'system'`,
  como el barrido de pagos (0034); la política de 0039 deja a `admin`, `system`
  y al dueño del pedido. El contexto se fija al empezar cada transacción
  (`set_config(..., true)` en un hook `after_begin`, `data/system_rls.py`),
  porque después de cada commit la sesión puede tomar otra conexión del pool.
- Sin Resend configurado no se toma ninguna fila, para no gastar intentos.

## Alternativas descartadas

- `BackgroundTasks` de FastAPI: se pierde el mail si el proceso cae o Resend
  falla, y no reintenta.
- Redis, Celery u otra cola: suma infraestructura y dependencias para un volumen
  de unos pocos mails por día.
- Mandar dentro del request: una caída de Resend demoraría o rompería el cambio
  de estado.

## Consecuencias

- Tiene que seguir siendo cierto: todo lo que cambia el estado de un pedido del
  portal escribe su fila en el mismo commit (`enqueue_notification` en los
  puertos de transición, comprobante y cancelación).
- Con varias réplicas de la API el `SKIP LOCKED` y el lease evitan envíos
  dobles; el orden entre mails del mismo pedido no está garantizado si uno
  reintenta.
- El mail de la cancelación a 24 h sale a tiempo solo con
  `PAYMENT_EXPIRY_SWEEP_ENABLED` encendido (PM1).
- Las filas no se borran; si la tabla crece se puede purgar lo `sent` viejo.
