# US-CAN-01 — Cancelar mi pedido antes de que lo confirmen

Objetivo: que el cliente cancele desde Mis pedidos un pedido en `new`, o pida la cancelación si ya hay un pago, y que Toscana resuelva esa solicitud antes de confirmar. Incluye el bug de hoy: un pago de Mercado Pago sobre un pedido ya cancelado se aprueba sin aviso.
Branch: sugerida `feat/us-can-01-cancelar-pedido`, sobre `main` con #115 y #120 mergeados (tocan `orders/router.py`). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + db + api) + frontend (portal y admin) + docs. Esfuerzo: L. Roles: `cliente` y `negocio` cancelan lo propio; admin resuelve.

## Historia

COMO cliente particular o negocio que acaba de hacer un pedido
QUIERO poder cancelarlo yo mismo desde Mis pedidos mientras siga en estado "Nuevo"
PARA corregir un error o un cambio de planes sin depender de que me contesten.

## Fuente de verdad

- Doc de US del 25/12 (US-2) con revisión de marketing del 26/12.
- Arquitectura de principal-engineer (26/12), sección US-2. Decisiones de Gaspar aplicadas: 4 (cancelar devuelve el uso del cupón), 5 (con pago de Mercado Pago en curso es solicitud), 6 (Toscana acepta o descarta la solicitud antes de confirmar).
- Diseño de product-designer (26/12), sección 3 (diálogo con dos variantes, estados después de confirmar, badges). D-D1 aprobada: "solicitud de cancelación".
- Código verificado en `main` (5abf71b, 2026-12-26):
  - `backend/src/domain/order_states.py`: `new → cancelled` permitido y sin efecto de stock.
  - `backend/src/domain/use_cases/transition_order_status.py`: bloquea con `lock_order`; un `new` cancelado no toca stock (se descuenta al confirmar). El criterio de la US "se devuelve el stock" no aplica: el stock no cambia.
  - `backend/src/domain/use_cases/confirm_receipt.py`: confirmar el comprobante lleva el pedido de `new` a `preparing`.
  - `backend/src/domain/use_cases/apply_payment_event.py` y `SQLOrderRepository.apply_payment_event`: las condiciones del `UPDATE` no miran el estado del pedido, así que un pago aprobado sobre un pedido `cancelled` se guarda sin aviso (bug).
  - `SQLOrderRepository.expire_pending_payment`: el vencimiento de 24 h cancela y devuelve el uso del cupón. La cancelación del admin (`PATCH /{order_id}/status`) no lo devuelve.
  - `backend/src/api/v1/orders/router.py` (1.583 líneas): `initiate_payment` (l. 251) ya responde 409 si el pedido no está en `new`; `get_my_order` (l. 624) valida dueño con 404; `patch_order_status` (l. 1362) responde 422 ante una transición inválida.
  - `backend/src/data/models.py`: `OrderORM` (l. 818), `OrderEventORM` (l. 307).
  - `frontend/src/components/orders/MyOrdersPage.tsx` (`STATUS_BADGES`, `PaymentBadge`); admin en `frontend/src/modules/orders/components/OrdersPage.tsx` y `OrderDetailPage.tsx`.
  - Elyx: `screens/my-orders.elyx`, `components/cards.elyx`, `components/feedback.elyx`.

## Specs

- S1. Endpoint `POST /api/v1/orders/mine/{code}/cancel`: dueño por sesión (otro usuario → 404, sin revelar que existe), 409 `order_not_cancellable` si no está en `new`, 200 con el pedido. Body con `extra="forbid"`: `reason` como `Literal` de "Me equivoqué al pedir", "Cambié la fecha", "Otro motivo" (opcional) y `note` de hasta 200 caracteres (solo con "Otro motivo"). Limitador de `rate_limit.py` con clave por usuario. CSRF como el resto (cookies SameSite=Strict y CORS cerrado).
- S2. Use case `CancelOwnOrder` en el dominio, un solo commit, reusa la máquina de estados bajo lock. La ruta solo valida y llama.
- S3. Sin pago: pasa a `cancelled`, `cancelled_by=customer`. El stock no cambia.
- S4. Con pago: queda como solicitud y el pedido sigue en `new` (`cancel_requested_at` con fecha). Cuenta como pago: pago aprobado (`paid_at`), Mercado Pago en curso (`payment_method=mercadopago` y `payment_status=pending`, decisión 5) y, según PC1, comprobante de transferencia subido y no rechazado. Efectivo nunca cuenta como pago.
- S5. "Cancelación pedida" no es un estado de la máquina. Columnas nuevas en `orders`: `cancel_requested_at`, `cancelled_by` (`customer`, `admin`, `system`), `cancel_reason`, `cancel_note`. Cada cancelación o solicitud escribe una fila en `order_events` con el estado anterior y el usuario.
- S6. Cupón (decisión 4): toda cancelación de un pedido con cupón devuelve un uso, con la misma consulta que `expire_pending_payment`. Se aplica a la cancelación del cliente y a la del admin (lectura literal de "cancelar devuelve el uso del cupón").
- S7. Admin (decisión 6): con una solicitud pendiente, confirmar el pedido responde 409 `cancel_request_pending`, tanto por `PATCH /{order_id}/status` como por `POST /{order_id}/receipt/confirm`. El admin acepta con el `PATCH` a `cancelled` que ya existe (queda `cancelled_by=admin` con `cancel_requested_at` puesto: "Cancelado a pedido del cliente") o descarta con un endpoint nuevo `POST /api/v1/orders/{order_id}/cancel-request/dismiss` (`require_admin`), que borra `cancel_requested_at` y registra el evento. La devolución del dinero es manual.
- S8. Bug de pago sobre cancelado: si llega un pago aprobado de Mercado Pago para un pedido `cancelled`, el pago se registra igual (la plata entró) y se escribe un evento en `order_events`. El admin ve el pedido marcado "Pagado después de cancelar" (derivado de `status=cancelled` y `paid_at` presente, sin columna nueva) en la lista y en el detalle. No se reabre el pedido.
- S9. Portal: botón "Cancelar pedido" (ghost, rojo, 44px) en el pie de la tarjeta de un pedido `new`, separado de las acciones frecuentes. Diálogo `alertdialog` en dos variantes (sin pago / con pago), foco inicial en "Volver", Escape cierra salvo mientras envía, motivo opcional con contador. Textos del diseño y de marketing en voseo.
- S10. Después de confirmar, sin toast: "Cancelaste el pedido." en la tarjeta y "Pagar con Mercado Pago" desaparece; con pago, badge "Cancelación pedida" (naranja) y "Recibimos tu solicitud de cancelación. Como ya pagaste, te escribimos por WhatsApp para coordinar la devolución."; 409 muestra "Toscana ya confirmó este pedido…" con "Escribir por WhatsApp" y refresca; error de red con reintento.
- S11. Confirmado o posterior: no hay botón; "Para cambios, escribinos por WhatsApp." con link visible de 44px en la tarjeta.
- S12. Ajustes de Mis pedidos del diseño: "Pendiente preparación" → "En preparación"; "Pendiente entrega" → "Listo para retirar" o "Listo para enviar" según modalidad; `PaymentBadge` en gris sin yellow ni blue; botones del pie de 44px; `as="main"` fuera del `Card.Root` del estado vacío; toasts de pago en voseo.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | `CancelOwnOrder` y regla de "con pago" (S2, S3, S4) | `backend/src/domain/use_cases/cancel_own_order.py` (nuevo), `backend/src/domain/order.py`, `backend/src/domain/repositories.py`, `backend/tests/unit/domain/test_cancel_own_order.py` (nuevo) | PC1 (solo la regla del comprobante) | Unit: `new` cash → cancelled; `new` MP sin iniciar → cancelled; MP `pending` → solicitud; `paid_at` → solicitud; transfer con comprobante vigente → según PC1; `confirmed` → error `order_not_cancellable`; segunda solicitud sobre una ya pedida → no duplica; el stock no se toca | done |
| T2 | backend (db) | Columnas de cancelación (S5) | `backend/migrations/NNNN_order_cancellation.sql` (tomó 0038: 0036 y 0037 son de #264 y #266), `backend/src/data/models.py` (`OrderORM`), `backend/tests/integration/data/test_migration_NNNN.py` (nuevo) | — | Formato de la 0030; columnas nulas por defecto; `cancelled_by` con `CHECK` en (`customer`, `admin`, `system`); pedidos existentes sin cambios; número tomado de `main` al implementar | done |
| T3 | backend (data) | Persistencia atómica: estado, solicitud, cupón y evento (S5, S6) | `backend/src/data/repositories/sql_order_repository.py`, `backend/tests/integration/data/test_order_repository.py` | T1, T2 | Integración: cancelar escribe estado, `cancelled_by`, motivo, evento y devuelve el cupón en un commit; si falla el evento no queda nada; dos cancelaciones concurrentes → una sola fila de evento y un solo uso devuelto | done |
| T4 | backend (api) | Endpoint del cliente (S1) | `backend/src/api/v1/orders/router.py`, `backend/src/api/v1/orders/schemas.py`, `backend/tests/integration/api/test_orders_cancel_api.py` (nuevo) | T3 | Integración: dueño cancela `new` → 200; otro usuario → 404; `confirmed` → 409; motivo fuera de la lista o `note` de 201 → 422; campo extra → 422; sin sesión → 401; ráfaga → 429; doble pedido simultáneo → se cancela una vez; después de cancelar, `POST /{id}/payment` → 409 | done |
| T5 | backend (domain + api) | Admin: bloqueo de confirmación, aceptar y descartar (S6, S7) | `transition_order_status.py`, `confirm_receipt.py`, `orders/router.py` (`patch_order_status`, `confirm_order_receipt`, endpoint `dismiss`), schemas, tests de integración | T3 | Integración: con solicitud, PATCH a `confirmed` → 409 `cancel_request_pending` y confirmar comprobante → 409; PATCH a `cancelled` → `cancelled_by=admin`, solicitud registrada y cupón devuelto; `dismiss` → solicitud borrada y evento; `dismiss` sin solicitud → 409; `negocio`/`cliente` → 403 | done |
| T6 | backend (domain + data) | Pago aprobado sobre pedido cancelado (S8) | `apply_payment_event.py`, `sql_order_repository.py` (`apply_payment_event`), `backend/src/api/v1/webhooks/`, `backend/tests/integration/api/test_webhooks_mercadopago.py` | T2 | Integración: webhook aprobado de un pedido `cancelled` → pago guardado, evento escrito, el pedido sigue `cancelled`; el detalle y la lista del admin exponen la marca "pagado después de cancelar"; idempotencia por `event_id` como hoy | done |
| T7 | backend (api) | Detalle de pedido con datos de cancelación | `_order_detail_schema` y `_detail_response` en `orders/router.py`, schemas | T3 | Integración: el portal ve `cancel_requested` y `cancelled_by`; el admin ve además motivo y nota; el portal no ve la nota de otro (sigue el 404) | done |
| T8 | frontend (portal) | Botón, diálogo y estados después de confirmar (S9, S10, S11) | `frontend/src/components/orders/MyOrdersPage.tsx`, `CancelOrderDialog.tsx` (nuevo), `frontend/src/services/ordersService.ts` (+ tests) | T4, T7 | Vitest: botón solo en `new`; variante con pago según los datos del pedido; foco inicial en "Volver" y vuelve al botón al cerrar; Escape no cierra mientras envía; 409 muestra el texto y el link de WhatsApp; resultado en la tarjeta con `aria-live`; axe sin violaciones | pending |
| T9 | frontend (portal) | Ajustes de Mis pedidos (S12) | `MyOrdersPage.tsx` (+ test) | T8 | Vitest: etiquetas nuevas de estado según modalidad; badge "Cancelación pedida"; `PaymentBadge` en gris; botones de 44px; un solo `main` | pending |
| T10 | frontend (admin) | Solicitud y marca de pago en el admin (S7, S8) | `frontend/src/modules/orders/components/OrdersPage.tsx`, `OrderDetailPage.tsx`, `frontend/src/modules/orders/service.ts` (+ tests) | T5, T6 | Vitest: badge "Cancelación pedida" con motivo; "Cancelar pedido" y "Descartar solicitud" en el detalle; "Confirmar" muestra el 409 si hay solicitud; marca "Pagado después de cancelar" | pending |
| T11 | frontend (diseño) | Elyx al día | `odd/elyx/design/screens/my-orders.elyx`, `components/cards.elyx`, `components/feedback.elyx`, `sync.json` vía `design_sync.py stamp` | T8, T9 | Los `.elyx` muestran el pie con "Cancelar pedido", el diálogo en sus dos variantes y los estados | pending |
| T12 | docs | Specs al día | `docs/specs/api_endpoints.md`, `docs/specs/p06_orders.md`, `docs/specs/p11_portal_checkout.md` | T5 | Endpoints `cancel` y `dismiss`, el 409 `cancel_request_pending` y la regla de "con pago" documentados | done |
| T13 | gate | Puerta final del PR | — | T1 a T12 | Runners verdes; e2e de ciclo de pedido con cancelación del cliente; CI verde | pending |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] IDOR probado con dos cuentas; RBAC del admin probado.
- [ ] Migración con su test y número libre en `main`.
- [ ] Regla nueva solo en el use case: `orders/router.py` no suma lógica de negocio.
- [ ] Elyx actualizado con `design_sync.py stamp`.
- [ ] Specs actualizadas (T12).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Casos de prueba (de la US, ajustados)

1. Pedido `new` sin pago: se cancela, el estado cambia y el stock no cambia.
2. Pedido `confirmed`: no hay botón; la API responde 409.
3. Doble clic o dos pestañas: se cancela una sola vez.
4. Pedido pagado con Mercado Pago, o con Mercado Pago en curso: queda como solicitud.
5. Después de cancelar, "Pagar con Mercado Pago" desaparece y la API de pago responde 409.
6. El admin ve el motivo y no puede confirmar hasta aceptar o descartar.
7. Cancelar con el diálogo cerrado con Escape no hace nada.
8. Pago aprobado que llega para un pedido cancelado: queda registrado y marcado para el admin.
9. Pedido con cupón cancelado: el cupón recupera un uso.

## Dependencias

- **#115 (US-SEC-07)** y **#120 (US-SEC-10)** tocan `backend/src/api/v1/orders/router.py`; **#114** toca `ordersService.ts`. Mergear antes o rebasear.
- US-MAIL-01 usa `cancelled_by` para elegir "Cancelaste" o "Cancelamos": esta va antes.
- Migraciones: provisoria 0037.

## Preguntas abiertas

- ~~PC1~~ **Decidida** (Gaspar, 1 ene 2027, vía scrum-master: "Sí, como recomendás"): un pedido por transferencia con comprobante subido y todavía sin confirmar queda como solicitud de cancelación.
- Default tomado (aprobado con el resto, 1 ene 2027): el cupón vuelve también cuando cancela el admin. Aceptar una solicitud manda "Cancelamos tu pedido" (lo hizo Toscana) y el admin lo ve como "Cancelado a pedido del cliente".

## Log

- L1 (2026-12-26): backlog creado por el Scrum Master desde la arquitectura de principal-engineer, el diseño de product-designer y la US del 25/12, contra `main` @ 5abf71b. Verificado en código que el pago aprobado no mira el estado del pedido y que la cancelación del admin no devuelve el cupón.
- L2 (2027-01-01): frontend T8 a T11 hechos en `feat/us-can-01-cancelar-pedido`, apilada sobre `feat/us-ent-01-envio-o-retiro` (#266). PC1 aplicada en el texto del diálogo (comprobante subido y no rechazado → solicitud); el backend decide. PR borrador; el backend T1 a T7 y T12 se suma a la misma rama. Contrato en el cuerpo del PR.
- L3 (2027-01-01): backend-developer hizo T1 a T7 y T12 con TDD. Migración 0038 (0036 y 0037 son de US-TRA-01 y US-ENT-01). PC1 marcada como decidida. Además de lo pedido: el comprobante rechazado también queda `cancelled_by=admin` y devuelve el cupón (misma regla de "toda cancelación"), y el vencimiento de 24 h queda `cancelled_by=system`. Cancelar dos veces devuelve el mismo resultado sin duplicar. e2e suma X1 y X2.
- L4 (2027-01-02): frontend alineado con `docs/` y `.claude/rules` a pedido de Gaspar. El diálogo pasó a `frontend/src/modules/orders/components/CancelOrderDialog.tsx` con react-hook-form + zod (`cancelOrderSchema` en `modules/orders/schema.ts`). El portal y el admin deciden por el campo `code` del 409 (`order_not_cancellable`, `cancel_request_pending`) con `apiErrorCode` de `lib/api.ts` y muestran el `detail` del backend; el admin vuelve a cargar el pedido ante `cancel_request_pending`. Prueba de accesibilidad con jest-axe en `OrderDetailPage.test.tsx`.
- L5 (2027-01-02): frontend de los ajustes del review de #267, aprobados por Gaspar. Admin: con un 409 `cancel_request_pending` al confirmar el comprobante o marcar pagado también se vuelve a cargar el pedido, y "Confirmar comprobante" no aparece con una solicitud pendiente; "Marcar pagado" ya no decide por el texto del error y dice en español los 409 conocidos. "Pagado después de cancelar" sale del campo `paid_after_cancel` del backend. Portal: el diálogo muestra el motivo que manda el backend en el 409 `order_not_cancellable` y lleva el foco a "Escribir por WhatsApp"; pagar o subir el comprobante de un pedido que se canceló en otra pestaña (409 `order_not_payable` o `receipt_order_terminal`) explica qué pasó y recarga la lista; la tarjeta deja de mostrar el resultado de la cancelación cuando la lista se recarga. Quedan del backend: el texto del 409 según el estado real, la etiqueta de un comprobante rechazado con solicitud pendiente y el PENDING vencido.
- L6 (2027-01-02): backend-developer, menores y la carrera del review de #267 (pedido de Gaspar "implementa todos menos el#270"). Pagar o subir comprobante de un pedido que se canceló en otra pestaña → 409 `order_not_payable` (el UPDATE mira `status = new`). El 409 `order_not_cancellable` dice lo que pasó: confirmado, entregado, cancelado por Toscana, vencido por falta de pago o ya cancelado. Cancelar un Mercado Pago `pending` de 24 h o más lo vence primero y no queda como solicitud. `orders.cancelled_at` (migración 0038) y `paid_after_cancel` solo cuando `paid_at` es posterior. Rechazar el comprobante con una solicitud pendiente cierra la solicitud (`cancel_request_dismissed`), así el admin no ve "Cancelado a pedido del cliente". Type hints en `_already_done`.
