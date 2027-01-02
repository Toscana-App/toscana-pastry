# US-ENT-01 — Elegir envío o retiro antes de cargar la dirección

Objetivo: que el checkout pida primero cómo se recibe el pedido y solo pida dirección si es envío. Hoy la dirección (paso 2) va antes de la modalidad (paso 3, `StepDelivery`): quien retira toca "Omitir (retiro)" sin haber elegido retiro, y quien omite y después elige "A domicilio" recibe "volvé al paso 2". Tampoco se dice dónde ni en qué horario se retira.
Branch: sugerida `feat/us-ent-01-envio-o-retiro`, sobre `main` (después de US-TRA-01 o rebaseando). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: frontend (la mayor parte) + backend (db + api + domain) + docs. Esfuerzo: M. Roles: `cliente` y `negocio` compran; admin carga los datos del local.

## Historia

COMO cliente que está terminando una compra
QUIERO elegir primero si lo envían o lo retiro, y que me pidan la dirección solo si hace falta
PARA terminar el pedido más rápido y sin volver atrás.

## Fuente de verdad

- Doc de US del 25/12 (US-5) con revisión de marketing del 26/12.
- Arquitectura de principal-engineer (26/12), sección US-5.
- Diseño de product-designer (26/12), sección 2. D-D3 aprobada por Gaspar: ninguna modalidad preseleccionada.
- Código verificado en `main` (5abf71b, 2026-12-26):
  - `backend/src/api/v1/orders/schemas.py`: `PortalOrderCreateRequest.delivery_mode: PortalDeliveryMode = 'delivery'` (l. 125): valor por defecto silencioso.
  - `backend/src/domain/order.py`: `DeliveryMode` (l. 25); `place_portal` (l. 132) rechaza envío sin dirección (`delivery_requires_address`) y fechas pasadas; `__post_init__` (l. 100) borra la dirección si es retiro.
  - `backend/src/api/v1/orders/router.py`: `_whatsapp_message` (l. 816).
  - `frontend/src/components/checkout/checkoutTypes.ts`: `STEP_TITLES` fijo de 5 pasos con "Dirección" antes de "Entrega".
  - `frontend/src/components/checkout/CheckoutFlow.tsx`, `StepAddress.tsx`, `StepDelivery.tsx`, `StepReview.tsx`; `frontend/src/components/orders/MyOrdersPage.tsx`; `frontend/src/components/portal/WhatsAppFloat.tsx`.
  - Elyx: `screens/checkout.elyx` y `components/navigation.elyx` (CheckoutFlow).

## Specs

- S1. Orden de pasos: Contacto → Entrega → Dirección (solo con envío) → Pago → Confirmar. Con retiro son 4 pasos. `STEP_TITLES` pasa a `stepsFor(mode)`.
- S2. Modalidad con dos tarjetas (`RadioCard`), sin preselección (D-D3). "Continuar" nunca se deshabilita: sin elegir, aparece "Elegí cómo recibís tu pedido." en `fg.error` y el foco va al grupo.
- S3. Nombres únicos en checkout, resumen, Mis pedidos, WhatsApp, PDF y mails: "Envío a domicilio" y "Retiro en el local". Un solo mapa: etiqueta en el dominio (`DeliveryMode`) para el backend y una constante en el frontend. Desaparecen "A domicilio", "Retiro" y "Retiro en tienda".
- S4. Retiro: "Retirá tu pedido en {dirección}, {horario}." con los datos del local. Si no están cargados: "Te pasamos la dirección por WhatsApp." Desaparece "volvé al paso 2".
- S5. Datos del local en una tabla nueva de una fila `storefront_settings` (`pickup_address`, `pickup_hours`), obligatorios en el formulario del admin. El portal los lee con `GET /api/v1/storefront` (con sesión). Admin: `GET`/`PUT /api/v1/admin/storefront-settings` (nombre de ruta provisorio) con `require_admin` y `extra="forbid"`.
- S6. API: `delivery_mode` pasa a obligatorio en `PortalOrderCreateRequest` (sin él → 422). Un pedido `pickup` sigue guardándose sin dirección aunque se mande una.
- S7. Envío: el paso Dirección es obligatorio y preselecciona la dirección predeterminada. Elegir una dirección no avanza solo (WCAG 3.2.2): avanza con "Continuar". Sin direcciones guardadas abre directo el formulario nuevo. Sale "Omitir (retiro)".
- S8. Volver atrás y cambiar de modalidad conserva fecha y dirección elegidas. El resumen muestra modalidad y dirección (de envío o del local).
- S9. Accesibilidad del diseño: indicador compacto "Paso 2 de 4 · Entrega" con barra en mobile, Steps completo en desktop; foco al título del paso al cambiar de paso y anuncio; botones de 48px en mobile; el botón flotante de WhatsApp no tapa "Continuar" en `/checkout`.
- S10. Caso de prueba de la US ajustado: el IDOR de "dirección ajena" no aplica (el portal manda la dirección como texto, no un id); se reemplaza por "retiro con dirección se guarda sin dirección".

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Etiquetas de modalidad (S3) | `backend/src/domain/order.py` (o `domain/delivery.py`), `backend/tests/unit/domain/` | — | Unit: `delivery` → "Envío a domicilio", `pickup` → "Retiro en el local"; `_whatsapp_message` y el PDF semanal usan la etiqueta | done |
| T2 | backend (db) | Migración `storefront_settings` (S5) | `backend/migrations/NNNN_storefront_settings.sql` (tomó 0037: 0036 es de US-TRA-01, #264), `backend/src/data/models.py`, `backend/tests/integration/data/test_migration_NNNN.py` (nuevo) | — | Formato de la 0030; tabla de una fila (`id='singleton'`); número tomado de `main` y de los PRs abiertos al implementar | done |
| T3 | backend (data + api) | Lectura del portal y edición del admin (S5) | repositorio nuevo en `backend/src/data/repositories/`, router nuevo `backend/src/api/v1/storefront/` registrado en `backend/src/main.py`, `backend/src/api/v1/admin/` (+ tests de integración y `test_admin_rbac_matrix.py`) | T2 | Integración: portal con sesión → 200 con dirección y horario o `null`; sin sesión → 401; PUT de admin con campos vacíos → 422; `negocio`/`cliente` → 403; campo extra → 422; textos con largo máximo | done |
| T4 | backend (api) | `delivery_mode` obligatorio (S6) | `backend/src/api/v1/orders/schemas.py`, `backend/tests/integration/api/test_orders_portal_api.py` | — | Integración: sin `delivery_mode` → 422; payload exacto que arma `StepReview` (retiro y envío) → 200; `pickup` con dirección → se guarda sin dirección; `delivery` sin dirección → 422 `delivery_requires_address` como hoy | done |
| T5 | frontend | Pasos condicionales y orden (S1, S8, S9) | `frontend/src/components/checkout/checkoutTypes.ts`, `CheckoutFlow.tsx` (+ tests) | T4 | Vitest: retiro → 4 pasos sin Dirección; envío → 5; cambiar de envío a retiro y volver conserva fecha y dirección; al cambiar de paso el foco va al título; indicador compacto en mobile | done |
| T6 | frontend | Paso Entrega con tarjetas (S2, S4) | `StepDelivery.tsx` (+ test), `frontend/src/services/` (servicio del storefront) | T3, T5 | Vitest: arranca sin modalidad; "Continuar" sin elegir muestra el error y mueve el foco; retiro muestra dirección y horario del local o el texto de WhatsApp si no hay; la etiqueta de fecha cambia según la modalidad; no aparece "volvé al paso 2"; axe sin violaciones | done |
| T7 | frontend | Paso Dirección sin avance automático (S7) | `StepAddress.tsx` (+ test) | T5 | Vitest: elegir con flechas no cambia de paso; "Continuar" avanza; la predeterminada viene elegida; sin direcciones abre el formulario; no existe "Omitir (retiro)" | done |
| T8 | frontend | Nombres únicos y resumen (S3, S8) | `StepReview.tsx`, `MyOrdersPage.tsx`, constante en `frontend/src/types/orders.ts` (+ tests), `WhatsAppFloat.tsx` | T1 | Vitest: resumen, éxito y Mis pedidos dicen "Envío a domicilio"/"Retiro en el local"; con retiro el resumen muestra la dirección del local; en `/checkout` el flotante no tapa "Continuar" | done |
| T9 | frontend | Formulario del admin (S5) | `frontend/src/modules/settings/components/SettingsPage.tsx` (+ test) | T3 | Vitest: dirección y horario obligatorios; guarda y muestra el error del 422 | done |
| T10 | frontend (diseño) | Elyx al día | `odd/elyx/design/screens/checkout.elyx`, `components/navigation.elyx`, `sync.json` vía `design_sync.py stamp` | T5 a T8 | Los `.elyx` muestran el nuevo orden, las tarjetas y el indicador; `sync.json` estampado con el script | done |
| T11 | docs | Specs al día | `docs/specs/api_endpoints.md`, `docs/specs/p11_portal_checkout.md`, `docs/specs/p05_settings.md` | T4 | `delivery_mode` obligatorio, endpoints del storefront y el nuevo orden de pasos documentados | done |
| T12 | gate | Puerta final del PR | — | T1 a T11 | Runners verdes; e2e del checkout actualizado; CI verde | done |

## DoD

- [ ] TDD por tarea.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] Ningún texto viejo de modalidad en el frontend ni en mensajes del backend.
- [ ] Migración con su test y número libre en `main`.
- [ ] Navegación completa con teclado; axe en los pasos 2 y 3.
- [ ] Elyx actualizado con `design_sync.py stamp`.
- [ ] Specs actualizadas (T11).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Casos de prueba (de la US, ajustados)

1. Retiro: el flujo tiene 4 pasos y no pide dirección.
2. Retiro: se ven dirección y horario del local en el paso y en el resumen.
3. Envío sin direcciones: obliga a crear una antes de seguir.
4. Envío con dirección predeterminada: queda preseleccionada.
5. Cambiar de envío a retiro y volver: la dirección elegida sigue ahí.
6. El pedido creado con retiro llega al backend sin dirección y con `delivery_mode=pickup`.
7. Retiro con dirección en el payload: se guarda sin dirección (reemplaza el caso de IDOR).
8. Navegación con teclado por todos los pasos.

## Dependencias

- Choca en frontend con US-TRA-01 (`StepReview.tsx`, `CheckoutFlow.tsx`, `MyOrdersPage.tsx`, `SettingsPage.tsx`): ir después o rebasear.
- `storefront_settings` la usan US-MAIL-01 (dirección y horario en el mail de retiro) y US-RES-01 (suma `allergen_notice`): esta va antes que ambas.
- Migraciones: provisoria 0036.

## Preguntas abiertas

- Ninguna.

## Log

- L1 (2026-12-26): backlog creado por el Scrum Master desde la arquitectura de principal-engineer, el diseño de product-designer y la US del 25/12, contra `main` @ 5abf71b.
- L2 (2027-01-01): frontend T5 a T10 hechos en `feat/us-ent-01-envio-o-retiro`, apilada sobre `feat/us-tra-01-datos-transferencia` (#264). PR borrador; el backend T1 a T4 y T11 se suma a la misma rama. Contrato que asume el frontend, en el cuerpo del PR.
- L3 (2027-01-01): backend-developer hizo T1 a T4 y T11 con TDD en esta rama. Migración 0037 (0036 es de US-TRA-01, #264). `GET /api/v1/storefront` devuelve siempre `{pickup_address, pickup_hours}`, con `null` hasta que el admin los carga, para que US-RES-01 sume `allergen_notice` sin cambiar la forma. Los dos campos hasta 200 caracteres, como el formulario. Rutas en `api/v1/storefront/` (portal y admin). `DeliveryMode.label` queda en el dominio; WhatsApp y el PDF semanal no lo usan todavía porque los pedidos del admin no tienen modalidad (ver el PR).
- L6 (2027-01-02): ajustes del review de #266, aprobados por Gaspar. La dirección nueva se suma a la lista y queda elegida al volver a Dirección. Si los datos del local no cargan, el resumen lo dice con Reintentar y no deja confirmar un retiro hasta verlos; cargando, tampoco. El error sale una sola vez, debajo de las opciones, y no en el nombre del radio. Continuar lleva el foco a la fecha cuando falta. La pantalla de éxito muestra la modalidad y dónde retirar o la dirección. Un horario que termina en punto no queda con doble punto. En el admin, el error del servidor se borra al editar. T5 a T10 y T12 marcadas `done`; T1 (WhatsApp y PDF con `DeliveryMode.label`) y el test de RBAC de `/admin/storefront-settings` quedan del backend.
- L7 (2027-01-02): backend-developer, menores del review de #266 (pedido de Gaspar "implementa todos menos el#270"). `/admin/storefront-settings` entra en `test_admin_rbac_matrix.py` (GET) con un test del PUT: `cliente` y `negocio` → 403, admin → 200. T1 en WhatsApp y el PDF semanal sigue abierto: los pedidos que carga el admin no guardan modalidad (la columna vale `delivery` por defecto), así que esos textos dirían "Envío a domicilio" sin que nadie lo haya elegido; queda a decisión de Gaspar.
