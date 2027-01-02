# US-TRA-01 — Ver los datos para transferir antes de subir el comprobante

Objetivo: que quien elige "Transferencia" vea alias, CBU/CVU, titular, banco, CUIT del titular, monto exacto y concepto (código del pedido), con botón Copiar, en el paso Pago, en la pantalla de pedido recibido y en Mis pedidos. Hoy el checkout dice "Te compartimos los datos bancarios" y en ningún lugar del repo hay alias ni CBU: el cliente no sabe a dónde transferir.
Branch: sugerida `feat/us-tra-01-datos-transferencia`, sobre `main` con #114 mergeado. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + db + api) + frontend + docs. Esfuerzo: M. Roles: admin edita; `cliente` y `negocio` con sesión ven.

## Historia

COMO cliente que elige pagar por transferencia
QUIERO ver el alias, CBU, titular y monto exacto en la misma pantalla donde subo el comprobante
PARA pagar en el momento sin tener que escribir por WhatsApp para pedir los datos.

## Fuente de verdad

- Doc de US del 25/12 (US-4) con revisión de marketing del 26/12.
- Arquitectura de principal-engineer (26/12), sección US-4, con las 8 decisiones aprobadas por Gaspar. Aplica la decisión 2: los datos se ven en el checkout para todo cliente con sesión (tabla cargada por el admin, con registro de cambios).
- Diseño UI/UX de product-designer (26/12), sección 1 (`TransferDetailsCard`, botón Copiar, estados, textos). D-M2 aprobada por Gaspar: va la frase antifraude.
- Código verificado en `main` (5abf71b, 2026-12-26):
  - `backend/src/api/v1/settings/router.py`: `PUT /tenant/settings` reemplaza `business_settings` entero y solo lo usa el admin. No sirve para los datos bancarios.
  - `backend/src/data/models.py`: `InvoicingSettingsORM` (l. 1060) es el patrón de tabla de una fila.
  - `backend/src/domain/invoicing.py`: `validate_cuit` (l. 157) ya existe.
  - `backend/src/domain/order.py`: `PaymentMethod.TRANSFER`; `place_portal` no valida que haya cuenta cargada.
  - `backend/src/api/v1/orders/router.py`: `create_order_portal` (l. 402), `list_my_orders` (l. 606), `get_my_order` (l. 624), `_order_detail_schema` (l. 361).
  - `frontend/src/components/checkout/StepPayment.tsx`, `StepReview.tsx` (pantalla de éxito), `PaymentCard.tsx`; `frontend/src/components/orders/ReceiptUploadSection.tsx`, `MyOrdersPage.tsx`; `frontend/src/modules/settings/components/SettingsPage.tsx`; `frontend/src/components/icons/sprite.tsx`.
  - Elyx: `screens/checkout.elyx` (CheckoutFlow, checkoutTypes) y `screens/my-orders.elyx` (MyOrdersPage) en `odd/elyx/design/sync.json`.

## Specs

- S1. Datos de la cuenta en una tabla nueva de una fila `transfer_accounts` (`id='singleton'`): alias, CBU/CVU, titular, banco, CUIT del titular, `updated_at`, `updated_by`. Solo en la base: nunca en variables de entorno, `NEXT_PUBLIC_*` ni código. Los tests usan valores falsos que pasen el dígito verificador.
- S2. Registro de cambios en `transfer_account_changes`, solo de alta: usuario, fecha, campo, valor anterior y nuevo. Se escribe en el mismo commit que el cambio (ADR 0003).
- S3. Validación pura en `backend/src/domain/bank_account.py`: CBU/CVU de 22 dígitos con sus dos dígitos verificadores, alias de 6 a 20 caracteres (`a-z`, `0-9`, `.`, `-`), CUIT con `validate_cuit`.
- S4. Admin: `GET` y `PUT /api/v1/admin/transfer-account` con `require_admin`, `extra="forbid"` y limitador por ruta. 403 para `negocio` y `cliente`.
- S5. Checkout: `GET /api/v1/payment-methods` (con sesión) devuelve los métodos disponibles y, si hay cuenta cargada, sus datos. Sin cuenta, Transferencia no se ofrece y `POST /orders` con `payment_method=transfer` responde 422 `transfer_not_available` (decisión 2).
- S6. Mis pedidos: el detalle del pedido (`/orders/mine` y `/orders/mine/{code}`) suma `transfer_instructions` solo si el pedido es por transferencia, está en `new` y no tiene comprobante vigente. Trae la cuenta vigente (sin copia por pedido), el monto a transferir como `Money` calculado en el servidor (total menos descuento) y el código como concepto. El frontend no calcula montos.
- S7. Frontend: un solo `TransferDetailsCard` para el paso Pago, la pantalla de pedido recibido y Mis pedidos, con el orden de filas, el formato de CBU en grupos de 4 (se copia sin espacios), el monto copiado como el string del backend (`12500.00`), el feedback "Copiado" con `aria-live`, el error de portapapeles y los estados del diseño.
- S8. Textos del diseño y de marketing: título "Transferí {monto} a esta cuenta", la bajada, "En el concepto, poné {código}.", "Antes de confirmar en tu banco, revisá que el titular sea {titular}.", la frase antifraude D-M2 y el comprobante en voseo. "Reference" pasa a "Referencia".
- S9. Admin: sección "Datos para transferencias" en Configuración. Después de un cambio, el admin ve un aviso "Los datos para transferencias cambiaron el {fecha} ({usuario})" durante 7 días (riesgo de fraude por cambio de cuenta destino; el plazo de 7 días es un default de este backlog, ajustable).
- S10. Fuera de alcance: mail a los admins cuando cambian los datos (necesita US-MAIL-01; queda como seguimiento), "configuración del tenant" (el proyecto es de una sola tienda: se llama "configuración de la tienda").

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Validación de la cuenta (S3) | `backend/src/domain/bank_account.py` (nuevo), `backend/tests/unit/domain/test_bank_account.py` (nuevo) | — | Unit: CBU válido de prueba pasa; 21 o 23 dígitos, letras o dígito verificador mal → `ValueError` con el campo; alias con mayúsculas se normaliza a minúsculas; alias de 5 o 21 caracteres o con `_` → error; CUIT inválido → error de `validate_cuit`; entidad inmutable (frozen dataclass) | done |
| T2 | backend (db) | Migración `transfer_accounts` y `transfer_account_changes` (S1, S2) | `backend/migrations/NNNN_transfer_accounts.sql` (nuevo, provisorio 0035), `backend/src/data/models.py`, `backend/tests/integration/data/test_migration_NNNN.py` (nuevo, patrón de `test_migration_0032.py`) | — | Formato de la 0030 (portable, solo Postgres, downgrade comentado); test de migración crea ambas tablas y la fila única se puede insertar una sola vez; número tomado de `main` y de los PRs abiertos el día de implementar | done |
| T3 | backend (data) | Repositorio con registro de cambios en el mismo commit (S2) | `backend/src/data/repositories/sql_transfer_account_repository.py` (nuevo), `backend/src/domain/repositories.py` (puerto), test de integración | T1, T2 | Integración: guardar sin cambios no escribe en `transfer_account_changes`; cambiar el alias escribe una fila con anterior y nuevo; si falla la escritura del registro, el cambio no queda (rollback) | done |
| T4 | backend (api) | Endpoints de admin (S4) | `backend/src/api/v1/admin/router.py`, `backend/src/api/v1/admin/schemas.py`, `backend/tests/integration/api/test_admin_transfer_account_api.py` (nuevo), `backend/tests/integration/api/test_admin_rbac_matrix.py` | T3 | Integración: GET vacío → 200 con `null`; PUT válido → 200 y registro; CBU inválido → 422; campo extra → 422; `negocio` y `cliente` → 403; sin sesión → 401; respuesta incluye `updated_at` y `updated_by` | done |
| T5 | backend (api) | Métodos de pago y bloqueo de transferencia sin cuenta (S5) | `backend/src/api/v1/orders/router.py` o router nuevo `backend/src/api/v1/payment_methods/` (registrar en `backend/src/main.py`), schemas, `backend/tests/integration/api/test_payment_methods_api.py` (nuevo), `test_orders_portal_api.py` | T3 | Integración: con cuenta → `transfer` disponible con sus datos; sin cuenta → no aparece; sin sesión → 401 (no se agrega a `PUBLIC_ROUTES`); `POST /orders` con transfer sin cuenta → 422 `transfer_not_available`; cash y mercadopago siguen igual | done |
| T6 | backend (api) | `transfer_instructions` en el detalle del pedido (S6) | `backend/src/api/v1/orders/router.py` (`_order_detail_schema`), `backend/src/api/v1/orders/schemas.py`, `test_orders_receipt_api.py` u otro de portal | T3 | Integración: pedido transfer `new` sin comprobante → instrucciones con monto = total − descuento (con cupón incluido) y concepto = código; con comprobante subido, cash, mercadopago o estado distinto de `new` → `null`; el admin cambia el alias → el pedido pendiente muestra el nuevo; otro usuario → 404 como hoy | done |
| T7 | frontend | `TransferDetailsCard` (S7, S8) | `frontend/src/modules/payments/components/TransferDetailsCard.tsx` (nuevo + test), `frontend/src/components/icons/sprite.tsx` (íconos `copy` y `check`), `frontend/src/types/orders.ts` | T5, T6 | Vitest: orden de filas del diseño; CBU se ve en grupos de 4 y "Copiar CBU" copia 22 dígitos sin espacios; monto copia `12500.00`; "Copiado" 2 s y región `aria-live` "Alias copiado"; error de portapapeles muestra el texto del diseño; botones de 44px con texto visible; axe sin violaciones | done |
| T8 | frontend | Paso Pago, pedido recibido y Mis pedidos (S5, S6, S8) | `StepPayment.tsx`, `StepReview.tsx`, `PaymentCard.tsx`, `CheckoutFlow.tsx`, `frontend/src/components/orders/MyOrdersPage.tsx`, `ReceiptUploadSection.tsx`, `frontend/src/services/ordersService.ts` (+ tests) | T7 | Vitest: Transferencia oculta si el servicio no la devuelve; la opción tiene `RadioGroup.ItemHiddenInput` y se elige igual con teclado (sin `onClick` en el `Box`); al elegirla se ve la tarjeta; éxito con transfer muestra tarjeta + comprobante y `PaymentCard` no muestra el aviso viejo; Mis pedidos muestra la tarjeta solo con `transfer_instructions`; skeleton y error con "Reintentar"; textos en voseo; "Referencia" | done |
| T9 | frontend | Formulario de admin (S4, S9) | `frontend/src/modules/settings/components/SettingsPage.tsx`, `frontend/src/modules/settings/hooks/useSettings.ts` o servicio nuevo (+ tests) | T4 | Vitest: carga y guarda; CBU inválido muestra el 422 en el campo; aviso de cambio visible si `updated_at` tiene menos de 7 días; `negocio` no ve la sección | done |
| T10 | frontend (diseño) | Elyx al día | `odd/elyx/design/screens/checkout.elyx`, `odd/elyx/design/screens/my-orders.elyx`, `sync.json` vía `design_sync.py stamp` | T8 | Los `.elyx` muestran la tarjeta en Pago, éxito y Mis pedidos; `sync.json` estampado con el script, no a mano | done |
| T11 | docs | Specs al día | `docs/specs/api_endpoints.md`, `docs/specs/p11_portal_checkout.md`, `docs/specs/p05_settings.md` | T6 | Endpoints nuevos, `transfer_instructions` y el 422 documentados | done |
| T12 | gate | Puerta final del PR | — | T1 a T11 | Runners verdes; CI verde (incluye `public-env.test.ts` y gitleaks: ningún dato bancario en el frontend) | done |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] Alias y CBU solo en la base; ningún valor real en el repo, en env ni en `NEXT_PUBLIC_*`.
- [ ] Migración con su test y número libre en `main`.
- [ ] RBAC probado (admin edita; `negocio` y `cliente` 403 al editar).
- [ ] Elyx actualizado con `design_sync.py stamp`.
- [ ] Specs actualizadas (T11).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Casos de prueba (de la US, ajustados)

1. Con datos cargados: elegir transferencia muestra alias, CBU, titular y monto.
2. "Copiar" copia exactamente el valor (sin espacios) y avisa "Copiado".
3. Sin datos cargados: no aparece la opción de transferencia y la API responde 422 si se fuerza.
4. El admin cambia el alias: los pedidos pendientes muestran el nuevo.
5. Mis pedidos muestra los datos solo mientras falta el comprobante.
6. CBU con largo o dígito verificador inválido en el admin: el formulario lo rechaza.
7. Lector de pantalla anuncia los datos y los botones de copiar.

## Dependencias

- **#114 (US-SEC-08, abierto)** toca `PaymentCard.tsx`, `ordersService.ts` y `lib/api.ts`: mergear antes o rebasear.
- US-ENT-01 toca `StepReview.tsx`, `CheckoutFlow.tsx`, `MyOrdersPage.tsx` y `SettingsPage.tsx`: ir en orden (esta primero) o rebasear la segunda.
- Migraciones: `main` llega a 0032; 0033 reservada por US-BAJA-01 (#173) y 0034 por US-UNI (#190). Provisoria 0035.

## Preguntas abiertas

- Ninguna que frene. Default tomado: el aviso de cambio de cuenta se ve 7 días (S9).

## Log

- L1 (2026-12-26): backlog creado por el Scrum Master desde la arquitectura de principal-engineer, el diseño de product-designer y la US del 25/12, contra `main` @ 5abf71b.
- L2 (2027-01-01): frontend T7, T8, T9 y T10 hechos en la rama `feat/us-tra-01-datos-transferencia` (PR borrador; el backend T1 a T6 y T11 se suma a la misma rama). Contrato que asume el frontend, en el cuerpo del PR. Sin concepto en el paso Pago (el pedido todavía no existe).
- L3 (2027-01-01): backend-developer hizo T1 a T6 y T11 con TDD en `feat/us-tra-01-datos-transferencia`. Migración 0036 (main ya llegaba a 0035). `POST /orders` con transfer sin cuenta → 422 `{code: "transfer_not_available", detail}`; `transfer_instructions.amount` es string con dos decimales. e2e suma T1 y carga la cuenta falsa en `build_ctx`.
- L5 (2027-01-02): ajustes del review de #264, aprobados por Gaspar. El paso Pago ya no muestra la cuenta ni el monto: el pedido todavía no existe y su monto puede diferir del total del carrito (redondeo); los datos con el monto del pedido (`transfer_instructions`) salen en la pantalla de pedido recibido y en Mis pedidos. Copiar: el nombre accesible sigue al texto "Copiado" y el error se anuncia. Formulario de admin: espacios y guiones valen igual en CBU y CUIT, el CUIT valida el dígito verificador, el error del servidor se borra al editar y los errores genéricos de largo llegan en español. T7 a T10 y T12 marcadas `done`.
- L6 (2027-01-02): backend-developer, menores del review de #264 (pedido de Gaspar "implementa todos menos el#270"). CBU y CUIT aceptan solo dígitos `0-9` (no los de ancho completo o arábigos) y el CUIT del titular valida su dígito verificador. Cada fila de `transfer_account_changes` guarda `changed_by_email`, así que el registro sigue diciendo quién cambió la cuenta aunque se borre el usuario. `transfer_accounts.version` sube con cada cambio: el GET y el PUT la devuelven, y un PUT con `version` vieja responde 409 `{code: "transfer_account_changed", detail}` sin tocar nada (`version` es opcional mientras el frontend no la mande). Los errores de largo del PUT llegan en español. Migración 0036 actualizada: `ADD COLUMN IF NOT EXISTS` para bases que ya la corrieron.
