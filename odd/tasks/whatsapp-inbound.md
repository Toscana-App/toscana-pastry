# WhatsApp inbound — respuestas del cliente + conexión Business (P10)

## Objetivo

Completar el bloque inbound de `docs/specs/p10_whatsapp.md` (UC-03/04/05), el
único de la spec P1–P13 sin implementar:

1. **Conexión de WhatsApp Business Cloud API por tenant** (UC-03): credenciales
   solo en backend, estado de conexión, guía de configuración.
2. **Webhook inbound** (UC-04): verificación de firma, idempotencia, registro
   de mensajes del cliente en un inbox y **notificación in-app** al owner.
3. **Reply automático opcional** (UC-05, toggle por tenant, default OFF): al
   recibir un mensaje en un thread con presupuesto asociado, el bot responde
   con el resumen de ese presupuesto.
4. **`BusinessApiProvider` real** sobre Meta Graph API (precondición): hoy el
   outbound usa `MockBusinessApiProvider` inyectado por DI; los estados
   `delivered/read/failed` (RF-P10-07) y el auto-reply requieren envío real.

- Baseline: `origin/main` @ `0a20630` (2026-12-05)
- Rama única para todo el trabajo: `feature/whatsapp-inbound`
- Migración: `0027_whatsapp_inbound.sql` (renumerado de 0021: 0020–0022 los
  ocupa la cadena de pedidos #85/#89/#90, 0023 AFIP #92, 0024 user_profile
  #96 y 0025/0026 business onboarding #98; verificar numero libre al
  implementar T2)
- Patrón de referencia en el repo: webhook `/webhooks/mercadopago`
  (`api/v1/webhooks/router.py`), settings singleton `/tenant/settings`,
  máquina de estados idempotente `domain/whatsapp_send.py` (`apply_status`)

## Investigación (pre-condición)

### Estado actual (origin/main)

Ya implementado y verificado en main:

- `WhatsAppProvider` (Protocol) + `WaMeProvider` + `MockBusinessApiProvider`
  (`domain/whatsapp_provider.py`); normalización E.164 y `wa.me` URLs.
- Envíos registrados con estados `sent/delivered/read/failed`,
  `GET /whatsapp/sends` + `/stats` + `POST /sends/{id}/resend`
  (RF-P10-07/08, con budget 500/día `BUSINESS_API_DAILY_LIMIT` ya chequeado).
- Links `POST /budgets/{id}/whatsapp-link` y `POST /orders/{id}/whatsapp-link`
  (template con ítems, tags, dirección, total y firma; RF-P10-01/02).

Falta (este ODD): todo lo inbound + conexión + provider real.

### Webhooks de Meta Cloud API (WhatsApp)

- **GET (verificación)**: Meta envía `hub.mode=subscribe`, `hub.verify_token` y
  `hub.challenge`; responder 200 con el `hub.challenge` cuando el token
  coincide con el del tenant. Endpoint público en la allow-list de
  `security.md` (se actualiza en T11).
- **POST (eventos)**: firma en header `X-Hub-Signature-256` =
  `sha256=HMAC-SHA256(app_secret, "{timestamp}.{verify_token}.{raw_body}")`
  (timestamp del header de firma); firma inválida → 401. Payload:
  `entry[].changes[].value` con `messaging_products: ["whatsapp"]` y:
  - `messages[]`: `{id, from, timestamp, type, text: {body}}` → mensaje
    inbound.
  - `statuses[]`: `{id (= message_id), status ∈ sent|delivered|read|failed,
    timestamp, errors?: {code, message}}` → actualiza el estado del envío
    existente (dedupe por `message_id`, RNF-P10-02).
- **Respuesta**: siempre 200 rápido (parseo + persistencia; el envío del
  auto-reply va asíncrono) para no quemar reintentos de Meta. Eventos de
  teléfonos no mapeados → log + 200 (no romper el reenvío de Meta).
- **Auto-reply**: la respuesta sale por el mismo endpoint de messages y queda
  dentro de la ventana de servicio de 24 h (se dispara por mensaje entrante).
- **Graph API**: versión pinneada en el provider (se verifica la estable
  vigente en el momento de implementar T4; se declara en el PR).

### Decisiones de diseño (sustentan el scope)

1. **Sin Chat SDK**: la spec nombra `chat` + `@chat-adapter/whatsapp` +
   `createRedisState`, pero son librerías Node/TypeScript y el repo no tiene
   servicio Node de backend (el frontend Next.js no es el lugar: la lógica de
   negocio y los datos viven en FastAPI). El bot aquí tiene un caso cerrado —
   notificar al owner y opcionalmente responder con el último presupuesto — que
   se cubre íntegro con un handler de webhook nativo en el backend. Corresponde
   a una desviación explícita de la letra de RF-P10-03: **requiere aprobación
   del owner** (los criterios de aceptación de la spec quedan cumplidos tal
   cual).
2. **Sin Redis**: el stack no tiene Redis. Dedupe y estado en Postgres
   (unique constraints); el "Redis → polling" de RNF-P10-03 se resuelve con
   persistencia inmediata en Postgres + polling del frontend (decisión §7 de
   `master_plan`: sin sockets en v1, SSE solo si aparece el caso).
3. **Provider real en scope**: `BusinessApiProvider` sobre Meta Graph API
   (`POST /{version}/{phone_number_id}/messages`, `type=text`) con mapeo de
   errores → `status=failed` + `failed_reason`. DI por conexión del tenant:
   conectado → real; sin conexión → `WaMeProvider` (degradación limpia,
   RNF-P10-04).
4. **Regla de capas**: toda decisión (validación de firma, dedupe, transición
   de estado, routing por thread, auto-reply) en `domain/` + use cases;
   repository = primitivas. Cero lógica de negocio en SQL (regla del owner).
5. **Seguridad**: RNF-P10-01 (cero tokens en frontend — GET de settings
   devuelve máscaras, nunca secretos), RNF-P10-05 (teléfonos mascarados en
   logs: `+54 9 11 ** ****12`), endpoint webhook público solo contra firma,
   inbox/settings admin-only (matriz RBAC en `security.md`, T11).

## Specs

- **S1 Conexión por tenant (RF-P10-05)**: `whatsapp_settings` singleton —
  `phone_number_id`, `access_token`, `app_secret`, `webhook_verify_token`,
  `auto_reply` (default false); estado derivado `connected` (los 4 campos
  presentes). `GET/PUT /tenant/whatsapp` (admin-only; PUT = reemplazo
  completo atómico, `extra="forbid"`; GET devuelve `token_masked`
  `****abcd` y `connected`, nunca el secreto).
- **S2 `BusinessApiProvider` real (RF-P10-07)**: cliente httpx a Graph API
  (versión pinneada), `send()` → `message_id`; errores HTTP/rechazo de Meta →
  `WhatsAppSendResult(status="failed", failed_reason=...)`. DI: conectado →
  real; no conectado → `WaMeProvider`. El budget 500/día (RNF-P10-06) debe
  cubrir también el envío inicial, no solo resend (verificar en T4).
- **S3 Webhook (RF-P10-03, RNF-P10-02)**: `GET /webhooks/whatsapp`
  (verificación con `webhook_verify_token` del tenant) +
  `POST /webhooks/whatsapp` (firma X-Hub-Signature-256; payload de Meta
  validado con Pydantic estricto; 401 firma inválida, 422 payload inválido,
  200 evento procesado o no mapeado). Dedupe por `message_id` en tabla propia
  (idempotente ante reintentos de Meta).
- **S4 Inbox inbound (UC-04, RNF-P10-03)**: `whatsapp_inbox_message`
  (`from` E.164, body, `wa_message_id` unique, referencia de thread
  `reference_kind/id` resuelta al último `whatsapp_send` hacia ese teléfono,
  `read_at`). API admin-only: `GET /whatsapp/inbox?page,page_size,unread`
  (unread primero), `GET /whatsapp/inbox/unread-count` (liviano, para polling),
  `POST /whatsapp/inbox/read` (mark-as-read masivo). Persistencia inmediata en
  el webhook (latencia webhook→dato < 5 s); visibilidad en cliente por polling
  del frontend (T10).
- **S5 Estados de envío por webhook (RF-P10-07)**: eventos `statuses[]`
  actualizan el `whatsapp_send` por `message_id` vía `apply_status` existente
  (idempotente, prioridad sent<delivered<read, `failed` terminal); envío
  inexistente → log + 200.
- **S6 Auto-reply (RF-P10-04)**: toggle `auto_reply` (default false). Mensaje
  inbound con thread de presupuesto → responde con el resumen de ese
  presupuesto (mismo template del `whatsapp-link` de ese presupuesto) vía
  provider real; sin presupuesto asociado o toggle OFF → no responde (log).
- **S7 Frontend — conexión**: sección "WhatsApp" en Configuración admin
  (`app/admin/settings`): form (phone number ID, access token, app secret,
  verify token), estado conectado/desconectado, toggle auto-reply, guía de
  configuración colapsable (pasos de Meta Business Manager). Sin tokens en el
  bundle (RNF-P10-01).
- **S8 Frontend — notificaciones in-app (UC-04)**: badge con `unread-count` en
  la navegación admin (polling 15 s + al volver al foco, solo con sesión
  admin), panel del inbox (quién, qué, cuándo, link al presupuesto/pedido
  asociado), mark-as-read al abrir; GA4 `wa_inbound_received` en el webhook
  (backend) y exposición del badge (frontend).

## Tasks

- T1 [backend, S1] Domain `WhatsAppConnection` (frozen dataclass: campos de
  conexión, validaciones, `connected` derivado, máscaras) + tests unitarios
- T2 [backend, S1/S3/S4] Migración `0027_whatsapp_inbound.sql`
  (`whatsapp_settings` singleton; `whatsapp_inbox_message` con unique
  `wa_message_id`; `whatsapp_webhook_events` con unique de dedupe; índices) +
  ORM + repositories + tests
- T3 [backend, S1] API `GET/PUT /tenant/whatsapp` (admin guard, secretos
  mascarados en GET, PUT reemplazo atómico `extra="forbid"`) + tests
- T4 [backend, S2] `BusinessApiProvider` real (httpx, Graph API versioned,
  mapeo de errores → failed+reason) + DI por conexión + chequeo del budget
  500/día en envío inicial + tests con fake de httpx
- T5 [backend, S3] `GET /webhooks/whatsapp` (verificación) +
  `POST /webhooks/whatsapp` (firma X-Hub-Signature-256, schema Pydantic del
  payload de Meta) + tests con fixtures Meta fijos
- T6 [backend, S3/S5] Use case `ProcessWhatsAppEvent`: dedupe por
  `message_id`, transición de estados vía `apply_status`, routing por thread,
  máscaras en logs + tests (idempotencia, evento duplicado, teléfono sin
  thread)
- T7 [backend, S4] Use cases + API del inbox (`/whatsapp/inbox`,
  `unread-count`, `read`) + tests
- T8 [backend, S6] Auto-reply (toggle, thread → último presupuesto → envío
  del resumen por provider) + tests (toggle OFF no responde, sin presupuesto
  no responde)
- T9 [frontend, S7] Sección WhatsApp en Configuración admin (form, estado,
  toggle, guía) + Vitest
- T10 [frontend, S8] Badge de notificaciones (polling 15 s + on-focus, solo
  admin) + panel del inbox (listado, mark-as-read, link a la referencia) +
  Vitest
- T11 [docs] `security.md`: allow-list pública + `/webhooks/whatsapp`, matriz
  RBAC (inbox y `/tenant/whatsapp` admin-only) + marcar tareas cumplidas de
  `docs/specs/p10_whatsapp.md`
- T12 [verificación] Suite e2e API (`backend/e2e/`): flujo completo con
  fixtures Meta (verificación → mensaje → status delivered/read → duplicado
  idempotente → auto-reply), matriz cross-rol 403, cero secretos en bundle de
  frontend; PR con estado real de cada gate

## Fuera de scope (v1)

- SSE/tiempo real (master §7: solo si aparece el caso; hoy polling).
- Chat SDK / multi-canal / adaptadores de otros providers.
- Respuesta automática genérica sin presupuesto asociado (UC-05 cubre solo el
  resumen del presupuesto del thread).
- Bot inbound para roles `negocio`/`cliente` en el portal (notificación es
  admin-only por diseño single-tenant).
- Media inbound (imágenes/audio de clientes): se registra como texto
  `[<tipo>]` en el inbox.
