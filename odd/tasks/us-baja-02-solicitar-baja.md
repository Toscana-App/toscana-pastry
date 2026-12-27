# US-BAJA-02 — El usuario pide la eliminación de su cuenta

Objetivo: que un cliente o negocio pida la baja desde Mi cuenta, quede sin acceso en el momento y vea hasta cuándo puede arrepentirse. Corresponde a la US de producto **US-BAJA-01**.
Branch: sugerida `feat/us-baja-02-solicitar-baja`, **sobre `main` con US-BAJA-01 mergeada**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + api) + frontend. Esfuerzo: L.

## Historia

COMO cliente o negocio del portal
QUIERO pedir la eliminación de mi cuenta desde Mi cuenta
PARA que Toscana deje de usar mis datos personales sin tener que escribir a nadie.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/AaKC3FDixoCFJ2q3MLXeTg (secciones 4 "Fechas", 5 "Endpoints" y "Solicitud", 6, 8, 9, 10 y 14 "US-BAJA-01").
- **Diseño UI/UX (manda en pantallas y textos):** Doc "Toscana · Diseño UI/UX de eliminación de cuenta", https://claude.ai/artifact/7dmw2PanyfFRkFMj8h34Cv (Pantallas 1, 2 y 3a; "Accesibilidad y movimiento"); maqueta https://claude.ai/artifact/NRxiRZpWbP6gUTgrA6S1GR.
- US de producto: https://claude.ai/artifact/SfYu8NPwwouC2kBWreD9yX (US-BAJA-01, casos T01-T05 y T16-T19, T23).
- Decisiones de Gaspar: D2 plazo de **5 días hábiles**; D7 sin sesión reciente; D8 sin mails; D10 pedidos en curso: avisar al pedir, bloquear al completar (2026-12-19). D12 sin escribir ELIMINAR, D13 botón visible y discreto, D14 se promete la fecha de recuperación garantizada (2026-12-13, diseño).
- Código verificado en `main` (2d9243d):
  - `frontend/src/app/(portal)/profile/page.tsx`: "Mi cuenta" con `ProfileCard`, `AddressBook` y "Cerrar sesión" (`variant="outline" colorPalette="red" size="sm"`).
  - `frontend/src/proxy.ts`: `/cuenta/*` no está en `PROTECTED_PREFIXES`, así que la página 3a ya queda pública.
  - `backend/src/domain/dashboard.py:11`: `BUSINESS_TZ_NAME = "America/Argentina/Buenos_Aires"`.
  - `backend/src/domain/state_machine.py`: `State`, `StateMachine`, `InvalidTransitionError`.
  - `backend/src/domain/order_states.py`: estados `new`, `confirmed`, `preparing`, `pending_delivery` (en curso), `delivered`, `cancelled`.
  - `backend/src/data/repositories/sql_refresh_token_repository.py`: `revoke_all_for_user` hace su propio `commit` (no sirve dentro del commit único).
  - Login: `POST /auth/login` (contraseña y bootstrap sin contraseña fuera de prod) en `auth/router.py`; `POST /auth/google/signin` en `auth/google.py` con 409 `detail={message,state}`.

## Specs

- S1. Fechas (dominio puro, `now` inyectado, zona `BUSINESS_TZ_NAME` movida a un módulo común): días hábiles = lunes a viernes, sin feriados en v1; `recoverable_until` = inicio del 2.º día hábil después de `requested_at`; `due_at` = `requested_at` + 5 días hábiles (D2). Se guardan al crear la solicitud y no se recalculan.
- S2. `AccountDeletionRequest` reusa `StateMachine`: `pending → cancelled`, `pending → completed`; finales `completed` y `cancelled`. Eventos `requested|cancelled|postponed|completed` sin datos personales.
- S3. `GET /api/v1/account/deletion-preview` (customer, negocio): 200 `{recoverable_until, due_at, active_order_codes}`; admin → 422.
- S4. `POST /api/v1/account/deletion-request`: **un método de repositorio, un commit** (patrón ADR 0003): `INSERT ... ON CONFLICT` sobre el índice parcial (si existe, se devuelve: 200), revocar todos los refresh tokens del usuario, vaciar `cart` y `cart_items`, `users.status = 'deactivated'`, evento `requested`. 201 nueva, 200 si ya había una `pending`; borra las cookies de sesión; admin → 422. La dependencia de esta ruta acepta al propio usuario `deactivated` (solo acá) para que un reintento con el access token vivo devuelva 200 y no 401. Sin `Idempotency-Key` (el índice alcanza). Rate limit 3/h con `user_or_ip_key` (#117), constante con nombre.
- S5. Login con cuenta `deactivated` (contraseña, bootstrap de dev y Google): **no se crea sesión**; 409 `JSONResponse {detail: "Tu cuenta está por eliminarse", code: "deletion_pending", requested_at, recoverable_until, due_at}`. La cookie de recuperación y la pantalla 3b son de US-BAJA-03.
- S6. Errores con `HTTPException` y `detail` en español; `JSONResponse` con `code` solo donde el frontend ramifica (`deletion_pending`). Sin dict en `detail`.
- S7. Front (diseño, Pantallas 1, 2 y 3a): botón "Eliminar mi cuenta" `variant="ghost" colorPalette="red"`, `minH="44px"`, 14 px, debajo de Cerrar sesión con `Separator` y `gap={10}`; oculto para admin. "Cerrar sesión" pasa a outline neutro de 44 px. Diálogo `role="alertdialog"` sin campo para escribir, foco inicial en Cancelar, tocar afuera no cierra, Escape cierra salvo mientras envía, Enter no confirma, aviso naranja con pedidos en curso, error de red con `role="alert"` y reintento, `_motionReduce`. Éxito: `router.replace("/cuenta/eliminacion-solicitada")` sin toast. Textos exactos: los del diseño (voseo, "solicitud", no "pedido").
- S8. Página pública `/cuenta/eliminacion-solicitada` (3a): "Recibimos tu solicitud", dos fechas en `DataList` formateadas es-AR con día de la semana, foco en el h1 al montar, botón "Ir al inicio". Las fechas llegan por query string en ISO 8601 desde la respuesta del POST; si faltan o no parsean, se muestra el texto sin fechas.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | domain | Zona horaria común y días hábiles (S1) | `backend/src/domain/business_time.py` (nuevo, recibe `BUSINESS_TZ_NAME`), `backend/src/domain/dashboard.py` (importa de ahí), `backend/tests/unit/domain/test_business_time.py` (nuevo) | US-BAJA-01 | Unit: pedido lunes, viernes a la noche, sábado y domingo; cambio de mes y de año; hora UTC que en Argentina cae en otro día; `recoverable_until` y `due_at` correctos; dashboard sigue verde sin cambios | pending |
| T2 | domain | `AccountDeletionRequest`, máquina de estados y eventos (S2) | `backend/src/domain/account_deletion.py` (nuevo), `backend/tests/unit/domain/test_account_deletion.py` (nuevo) | T1 | Unit: transiciones válidas e inválidas (`completed → pending`, `cancelled → completed` fallan); cobertura > 90 % | pending |
| T3 | domain | Puerto `AccountDeletionRepository` y fake | `backend/src/domain/account_deletion.py` (o `domain/repositories.py`), fake en `backend/tests/` | T2 | El caso de uso no ve SQL; el fake cumple los mismos tests de contrato que T4 | pending |
| T4 | data | `request_deletion` en un commit (S4) | `backend/src/data/repositories/sql_account_deletion_repository.py` (nuevo), `backend/tests/integration/data/test_account_deletion_repository.py` (nuevo) | T3 | Integración: crea solicitud `pending` con fechas, revoca todos los refresh tokens, vacía carrito, `users.status = deactivated`, evento `requested`, todo o nada (excepción a mitad → nada cambia); dos llamadas en paralelo (`asyncio.gather`) → una sola fila y la misma solicitud (caso T02) | pending |
| T5 | data | Códigos de pedidos en curso del usuario | `backend/src/data/repositories/sql_account_deletion_repository.py` (o `sql_order_repository.py`), test de integración | T3 | Integración: devuelve solo los códigos en `new`, `confirmed`, `preparing`, `pending_delivery` del `customer_id`; ignora `delivered` y `cancelled` y pedidos de otros | pending |
| T6 | api | `GET /account/deletion-preview` y `POST /account/deletion-request` (S3, S4, S6) | `backend/src/api/v1/account_deletion/__init__.py`, `router.py`, `schemas.py`, `dependencies.py` (nuevos), `backend/src/main.py`, `backend/tests/integration/api/test_account_deletion_api.py` (nuevo) | T4, T5 | Integración: 201 con fechas y cookies borradas (T01); segunda llamada con el mismo access token → 200 misma solicitud (T02); con pedido en curso → 201 y los códigos (T03); después del POST, `/profile` → 401 (T04); admin → 422 (T05); sin sesión → 401; cuarto pedido en una hora → 429; schemas con `extra="forbid"` y sin id de usuario en body ni URL | pending |
| T7 | api | Login con cuenta desactivada → 409 `deletion_pending` (S5) | `backend/src/api/v1/auth/router.py`, `backend/src/api/v1/auth/google.py`, `backend/src/domain/use_cases/authenticate_with_password.py`, `google_sign_in.py` y `authenticate_user.py` (resultado nuevo), tests en `test_auth_password_flows_api.py`, `test_google_auth_api.py`, `test_auth_api.py` | T6 | Integración: contraseña correcta, Google y bootstrap de dev con cuenta `deactivated` → 409 con `code: "deletion_pending"` y las tres fechas, sin `Set-Cookie` de sesión ni fila nueva en `refresh_tokens`; contraseña incorrecta sigue 401 genérico (no revela el estado) | pending |
| T8 | frontend | Servicio y tipos | `frontend/src/services/accountDeletionService.ts` (+ `.test.ts`), `frontend/src/types/accountDeletion.ts` (nuevos) | T6 | Vitest: `getDeletionPreview()` y `requestDeletion()` llaman a las rutas con `credentials` del cliente de `lib/api.ts`; 200 y 201 se tratan como éxito | pending |
| T9 | frontend | Botón en Mi cuenta y Cerrar sesión neutral (S7, Pantalla 1) | `frontend/src/app/(portal)/profile/page.tsx`, `frontend/src/components/profile/DeleteAccountSection.tsx` (+ test, nuevos) | T8 | Vitest (T16): como customer y negocio el botón está al final con nombre accesible "Eliminar mi cuenta" y 44 px; como admin no se renderiza; Cerrar sesión ya no es rojo | pending |
| T10 | frontend | Diálogo de confirmación (S7, Pantalla 2) | `frontend/src/components/profile/DeleteAccountDialog.tsx` (+ test, nuevos) | T9 | Vitest: al abrir pide el preview y muestra la fecha de recuperación; foco inicial en Cancelar y vuelve al botón al cerrar (T23); Cancelar cierra sin llamar al POST (T17); con pedidos en curso muestra el aviso con cantidad y códigos y deja confirmar; error de red → aviso `role="alert"` y reintento (T19); mientras envía, Escape no cierra y Cancelar queda deshabilitado; Enter no confirma | pending |
| T11 | frontend | Página pública "Recibimos tu solicitud" (S8, Pantalla 3a) | `frontend/src/app/cuenta/eliminacion-solicitada/page.tsx` (+ test, nuevos) | T10 | Vitest (T18): con fechas válidas en la URL las muestra en es-AR con día de la semana; sin fechas o inválidas, texto sin fechas; foco en el h1; "Ir al inicio" lleva a `/`; la ruta no exige sesión (`proxy.test.ts` sigue verde) | pending |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test`, build y Lighthouse del CI verdes.
- [ ] Textos iguales a los del diseño (voseo; "solicitud", nunca "pedido" para la baja); sin emoji ni frases de culpa.
- [ ] Revisión del botón y el diálogo contra `DESIGN.md` (44 px, `red.fg` para texto, contraste AA).
- [ ] Logs con `user_id` y `request_id`, nunca email.
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por US-BAJA-01.**
- `auth/router.py` y `LoginForm.tsx` también los tocan #136 y #172: esta US va después de ambos.
- **Sale a producción junto con US-BAJA-03** (PB1, cerrada por Gaspar el 2026-12-19): sin 03, quien pidió la baja no tiene cómo recuperar la cuenta al volver a entrar. Se puede mergear antes, pero no desplegar sola.

## Preguntas abiertas

- Ninguna. PB1 cerrada (2026-12-19): 02 y 03 salen juntas a producción.

## Log

- L1 (2026-12-19): backlog creado por el Scrum Master. Tomado de la arquitectura: sin `Idempotency-Key` (el diseño lo mencionaba para el reintento). Agregado frente a la arquitectura: el login con contraseña (en `main` desde 0030) también responde `deletion_pending`. Decisión por defecto (reversible): las fechas de 3a van por query string porque la sesión ya está cerrada al llegar.
- L2 (2026-12-19): Gaspar aprobó las recomendaciones ("Sí, todo como recomendás", 04:01 UTC). PB1 cerrada: 02 y 03 salen juntas a producción.
