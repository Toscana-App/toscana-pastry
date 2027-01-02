# US-MAIL-01 — Recibir un email cuando cambia el estado de mi pedido

Objetivo: que el cliente reciba un mail cuando Toscana confirma su pedido, cuando está listo para retirar o sale para su domicilio, cuando se cancela y cuando se entrega, sin perder el aviso si Resend falla y sin duplicados. Hoy el backend solo manda el mail de recuperar contraseña.
Branch: sugerida `feat/us-mail-01-avisos-de-estado`, sobre `main` con US-CAN-01 y US-ENT-01 mergeadas. Delivery: ask-on-risk. Runners: `uv run pytest -q` (incluye los tests de Postgres), `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + db + api + infra de la API) + frontend + docs (ADR). Esfuerzo: L. Roles: `cliente` y `negocio` reciben; nadie más dispara mails a mano.

## Historia

COMO cliente particular o negocio con un pedido en curso
QUIERO recibir un email cuando mi pedido se confirma, cuando está listo para retirar o para enviar, y cuando se entrega
PARA saber cuándo está mi pedido sin tener que entrar a revisar ni preguntar.

## Fuente de verdad

- Doc de US del 25/12 (US-3) con revisión de marketing del 26/12.
- Arquitectura de principal-engineer (26/12), sección US-3. Decisiones de Gaspar aplicadas: 1 (tabla outbox + despachador dentro de la API, sin dependencias nuevas) y 7 (la cancelación automática a 24 h sin pago manda "Cancelamos tu pedido" con una línea de que no se completó el pago).
- Diseño de product-designer (26/12), sección 5 (estructura, contenido por estado, perfil y baja). D-D2 (mail "Cancelaste tu pedido" aparte) y D-D4 ("Toscana" en asunto, alt del logo y pie) aprobadas por Gaspar.
- Código verificado en `main` (5abf71b, 2026-12-26):
  - `backend/src/domain/email.py`: puerto `EmailSender`; `EmailMessage` tiene `to`, `subject`, `html`, `attachments` (sin texto plano ni headers).
  - `backend/src/data/mail/resend.py`: adapter con httpx, sin `Idempotency-Key`.
  - `backend/src/data/mail/templates.py`: solo `build_password_reset_email`, con "Pastelería Toscana" y el pie en ustedeo.
  - Cambios de estado: `TransitionOrderStatus` (PATCH del admin), `ConfirmReceipt` (`new → confirmed → preparing`), `SQLOrderRepository.expire_pending_payment` (24 h) y, con US-CAN-01, `CancelOwnOrder`.
  - El vencimiento de 24 h corre solo cuando el cliente vuelve a `POST` o `GET /orders/{id}/payment` (`_expire_if_due`, l. 241 de `orders/router.py`). No hay tarea que lo barra: si el cliente no vuelve, el pedido sigue en `new` y el mail nunca sale (ver PM1).
  - `backend/src/main.py`: ya usa `asynccontextmanager` para el lifespan.
  - `backend/tests/integration/api/test_public_routes_allowlist.py`: `PUBLIC_ROUTES`.
  - `backend/migrations/0018_rls_role_policies.sql`: RLS de `orders` por dueño; un proceso sin usuario no ve filas.
  - `frontend/src/components/profile/ProfileCard.tsx`; `backend/src/api/v1/profile/`.
  - ADR en `docs/adr/` hasta 0003; 0004 reservado por US-BAJA.

## Specs

- S1. Eventos que mandan mail: `confirmed`, `pending_delivery` (dos variantes: retiro y envío), `cancelled` por Toscana, `cancelled` por el cliente, `cancelled` por el sistema (24 h sin pago, decisión 7) y `delivered`. `preparing` no manda mail. Asuntos, titulares y líneas del diseño.
- S2. Outbox: tabla `order_notifications` que se escribe en el mismo commit que el cambio de estado, con clave única por pedido y evento. Todo lo que cambia el estado la escribe: PATCH del admin, confirmación del comprobante, `CancelOwnOrder` y el vencimiento de 24 h.
- S3. Despachador dentro de la API: arranca en el lifespan, toma filas con `FOR UPDATE SKIP LOCKED`, reintenta con espera creciente hasta un máximo de intentos, marca enviado o fallido y no bloquea requests. Se puede apagar por configuración (tests y entornos sin Resend). Sin dependencias nuevas. ADR con el número libre siguiente (provisorio 0005).
- S4. Sin duplicados: una fila por cambio de estado y la misma clave como `Idempotency-Key` hacia Resend.
- S5. RLS: la migración suma una política para el rol de sistema (`app.current_role = 'system'`) en `orders` y `order_notifications`, con test en Postgres con el rol `toscana_app`.
- S6. Destinatarios: solo pedidos cuyo cliente es usuario del portal con email. Pedidos que carga el admin para un cliente sin cuenta (`customers`, sin email) no mandan nada. Cuentas en baja (US-BAJA, si está en `main` al implementar) no reciben avisos. La preferencia se mira al despachar, así apagar el switch frena lo que está en cola.
- S7. Preferencia `users.order_status_emails`, verdadera por defecto. `GET`/`PATCH /api/v1/profile` la exponen. Perfil: switch "Avisarme por email los cambios de mis pedidos" con la bajada del diseño.
- S8. Baja sin login: ruta pública `/api/v1/public/order-emails/unsubscribe`, en `PUBLIC_ROUTES`, con limitador por IP y `Cache-Control: no-store`. Token firmado (HMAC con clave derivada de `SECRET_KEY` y el propósito) con usuario y vencimiento; no abre sesión. El `GET` muestra la página con un botón y el `POST` aplica la baja (los antivirus abren los links). Headers `List-Unsubscribe` y `List-Unsubscribe-Post`. Página: "Listo, ya no te vamos a mandar avisos de tus pedidos." y el link a la cuenta.
- S9. Contenido: layout compartido con el mail de contraseña (`_layout`), versión de texto plano, preheader, progreso en texto, detalle (código, modalidad con la etiqueta de US-ENT-01, fecha), "Ver mi pedido" a Mis pedidos con `BASE_URL` (exige login, no lleva sesión). Con envío no sale la dirección del cliente; con retiro sale la del local (`storefront_settings`). Sin datos de pago. Datos del cliente escapados. Sin promociones.
- S10. Marca: "Toscana" en asunto, alt del logo y pie, también en el mail de contraseña, que además pasa a voseo ("Si no lo pediste, podés ignorar este mail.").
- S11. `EmailMessage` suma `text` y `headers`; el adapter de Resend los manda junto con `Idempotency-Key`.
- S12. Deploy: SPF, DKIM y DMARC del dominio en Resend van en el checklist de deploy; dependen de la info de producción (D1), que sigue pendiente.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | docs | ADR del outbox y el despachador (S2, S3, S4) | `docs/adr/NNNN-order-status-email-outbox.md` (nuevo, provisorio 0005) | — | El ADR explica por qué no `BackgroundTasks` ni Redis, el lock, los reintentos, la idempotencia y la política RLS de sistema | done |
| T2 | backend (domain) | Eventos, plantilla elegida y política de reintentos (S1, S4, S6) | `backend/src/domain/order_notifications.py` (nuevo), `backend/tests/unit/domain/test_order_notifications.py` (nuevo) | — | Unit: cada transición mapea al evento correcto (`preparing` → ninguno; `cancelled` + `cancelled_by` → tres variantes; `pending_delivery` + modalidad → dos); clave idempotente estable; espera creciente y tope de intentos; sin email o preferencia apagada → no enviar | done |
| T3 | backend (db) | Migración: preferencia, outbox y RLS de sistema (S2, S5, S7) | `backend/migrations/NNNN_order_status_emails.sql` (nuevo, provisorio 0038), `backend/src/data/models.py`, `backend/tests/integration/data/test_migration_NNNN.py` (nuevo), test de RLS en Postgres | — | Formato de la 0030; `users.order_status_emails` `DEFAULT true`; clave única (pedido, evento); política de sistema con test usando `toscana_app`; va después de la 0033 de la baja (toca `users`); número tomado de `main` al implementar | done |
| T4 | backend (data + domain) | Escribir la fila en cada cambio de estado (S2) | `transition_order_status.py`, `confirm_receipt.py`, `cancel_own_order.py` (US-CAN-01), `sql_order_repository.py` (`expire_pending_payment`), repositorio de notificaciones nuevo (+ tests de integración) | T2, T3 | Integración: PATCH a `confirmed` → una fila; confirmar comprobante → una fila `confirmed` (no una por cada salto); cancelar del cliente, del admin y por 24 h → fila con su variante; si el cambio de estado hace rollback, no queda fila; el mismo cambio procesado dos veces → una fila | done |
| T5 | backend (data) | Mail: texto plano, headers e idempotencia (S11) | `backend/src/domain/email.py`, `backend/src/data/mail/resend.py`, `backend/tests/unit/data/` (adapter con transporte simulado) | — | Unit: el payload a Resend lleva `text`, `headers` y el header `Idempotency-Key`; sin configurar sigue el comportamiento de hoy | done |
| T6 | backend (data) | Plantillas (S9, S10) | `backend/src/data/mail/templates.py` (+ tests) | T2, T5 | Unit: `_layout` compartido; los seis contenidos del diseño con asunto, titular y línea; con envío no aparece la dirección del cliente; con retiro aparece la del local; datos escapados; texto plano equivalente; mail de contraseña con "Toscana" y voseo | done |
| T7 | backend (api) | Despachador en el lifespan (S3, S4, S6) | `backend/src/main.py`, módulo nuevo en `backend/src/data/` o `backend/src/api/v1/`, `backend/src/core/config.py` (switch), tests de integración | T4, T6 | Integración: con Resend simulado manda y marca enviado; Resend caído → reintenta y manda después; dos despachadores no mandan la misma fila; preferencia apagada antes de despachar → no manda; usuario sin email → marca descartado sin error; apagado por config no arranca | done |
| T8 | backend (api) | Preferencia en el perfil (S7) | `backend/src/api/v1/profile/router.py`, `schemas.py`, `backend/src/domain/profile.py`, `test_profile_api.py` | T3 | Integración: GET devuelve `order_status_emails`; PATCH la cambia; campo extra → 422 | done |
| T9 | backend (api) | Baja sin login (S8) | router público nuevo, token en `backend/src/domain/` o `backend/src/core/`, `test_public_routes_allowlist.py`, test nuevo | T3 | Integración: GET con token válido → página con botón y no cambia nada; POST → baja aplicada; token vencido, adulterado o de otro propósito → 400 sin revelar el usuario; el token no sirve para iniciar sesión; 429 por IP; `Cache-Control: no-store` | done |
| T10 | frontend | Switch en el perfil (S7) | `frontend/src/components/profile/ProfileCard.tsx`, servicio de perfil (+ test) | T8 | Vitest: switch con la receta de DESIGN.md, activado por defecto, guarda el cambio y muestra error si falla; axe sin violaciones | pending |
| T11 | docs | Specs, deploy y textos | `docs/specs/api_endpoints.md`, `docs/specs/security.md` (ruta pública nueva), sección de deploy de `README.md` con SPF/DKIM/DMARC (S12) | T9 | Endpoints y ruta pública documentados; checklist con el pendiente de D1 | done |
| T12 | gate | Puerta final del PR | — | T1 a T11 | Runners verdes, con los tests de Postgres; prueba manual en Gmail web y móvil anotada en el Log; CI verde | pending |
| T13 | backend | Barrido de pedidos vencidos a 24 h (PM1) | despachador de T7, `sql_order_repository.py` | PM1, T7 | Solo si Gaspar dice que sí: el despachador también vence los pedidos de Mercado Pago con pago iniciado hace 24 h, con la misma consulta de `expire_pending_payment`, y el mail sale aunque el cliente no vuelva | done |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` (con Postgres) y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] Resend simulado en todos los tests; la API key solo en variables de entorno (hook anti-secretos y gitleaks verdes).
- [ ] ADR aprobado en el PR.
- [ ] Migración con su test de RLS en Postgres y número libre en `main`.
- [ ] Specs y checklist de deploy actualizados (T11).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Casos de prueba (de la US, ajustados)

1. Admin confirma un pedido: el cliente recibe un mail con el código correcto.
2. Cliente con el switch apagado: no recibe nada.
3. Link de baja: apaga la preferencia y muestra la confirmación.
4. Resend caído: el estado se guarda y el mail sale al reintentar.
5. Pedido cargado por el admin para un cliente sin cuenta: no falla y no manda.
6. Mismo cambio de estado procesado dos veces: un solo mail.
7. Cliente cancela: recibe "Cancelaste tu pedido"; Toscana cancela: "Cancelamos tu pedido"; 24 h sin pago: "Cancelamos tu pedido" con la línea del pago.
8. El mail se ve bien en Gmail web y móvil.

## Dependencias

- **US-CAN-01** (`cancelled_by`, `CancelOwnOrder`) y **US-ENT-01** (`storefront_settings`, etiquetas de modalidad): mergeadas antes.
- **US-BAJA-01** (#173, solo docs por ahora): su migración 0033 toca `users`; esta va después. Si US-BAJA-01 ya está en `main`, las cuentas en baja se excluyen acá; si no, US-BAJA-01 suma ese filtro.
- **#136** toca `backend/src/main.py`: mergear antes o rebasear.
- Las reglas de FastAPI (#124, sin merge) prohíben `BackgroundTasks` para lo que no se puede perder: este diseño las respeta.
- Migraciones: provisoria 0038. ADR provisorio 0005.

## Preguntas abiertas

- PM1 — **decidida (Gaspar, 2027-01-01: "Sí, como recomendás")**: sí, se barren. Ya lo hace el `payment-expiry-sweep` de `main` (tarea del lifespan cada 5 min, `PAYMENT_EXPIRY_SWEEP_ENABLED`); esta US solo suma que `expire_pending_payment` escriba la fila `cancelled_unpaid`, así el mail sale aunque el cliente no vuelva. Texto original: hoy la cancelación automática a 24 h solo ocurre si el cliente vuelve a abrir el pago, así que el mail de la decisión 7 puede no salir nunca. ¿El despachador también barre esos pedidos cada pocos minutos? Recomendación: sí; es la misma consulta que ya existe y hace que el pedido se cancele y el mail salga a tiempo. Alternativa: dejarlo como hoy y que el mail salga solo cuando el vencimiento ocurra.

## Log

- L1 (2026-12-26): backlog creado por el Scrum Master desde la arquitectura de principal-engineer, el diseño de product-designer y la US del 25/12, contra `main` @ 5abf71b. Verificado en código que el vencimiento de 24 h es perezoso (solo al consultar el pago).
- L2 (2027-01-01): frontend T10 hecho en `feat/us-mail-01-avisos-de-estado` (sobre `main`): switch en Mi cuenta para `cliente` y `negocio`. PR borrador; el backend T1 a T9, T11 y T13 (PM1 aprobada) se suma a la misma rama.
- L3 (2027-01-01): backend T1 a T9, T11 y T13 hechos en la misma rama, apilada sobre US-CAN-01 (#267). Migración **0039** (0036 a 0038 son de US-4, US-5 y US-2); ADR **0009** (la 0005 ya estaba tomada). T13 sin código nuevo de barrido: lo cubre el `payment-expiry-sweep` de `main`, que ahora encola `cancelled_unpaid`. Despachador `data/order_notification_dispatcher.py` con `ORDER_EMAILS_ENABLED` (apagado por defecto) e intervalo de 60 s; reintentos a 1, 2, 4, 8 y 16 min, `failed` al sexto. Baja pública con token HMAC de 365 días, GET con botón y POST que aplica (también el one-click de RFC 8058). US-BAJA no está en `main`: no hay campo de cuenta en baja para filtrar, queda para US-BAJA-01. T12: falta la prueba manual en Gmail web y móvil (necesita Resend configurado) y el CI.
- L4 (2027-01-02): a pedido de Gaspar, el interruptor de avisos pasó a `frontend/src/modules/profile/components/OrderEmailsSwitch.tsx` (lo nuevo va en `modules/`, `docs/frontend/README.md`) y se sumó `m/profile` a la fila "Sesión y cuentas" de `docs/features/README.md`.
- L6 (2027-01-02): backend-developer, menores del review de #268 (pedido de Gaspar "implementa todos menos el#270"). Un aviso que el pedido ya dejó atrás no sale (queda `skipped`): por ejemplo, un "Confirmamos tu pedido" que reintenta cuando el pedido ya está cancelado o listo para retirar. El link de baja se firma con `users.order_emails_enabled_at` (nueva columna en la 0039), así que al volver a activar los avisos los links viejos dejan de valer; bajarse dos veces sigue andando. El límite de la baja es por link (20/min) más un tope de 300/min por IP. El PATCH de perfil escribe solo los campos que recibe, en un UPDATE, y no pisa una baja hecha al mismo tiempo. `_update(..., **values: object)` ya tenía tipo.
