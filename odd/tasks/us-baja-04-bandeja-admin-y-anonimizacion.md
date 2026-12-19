# US-BAJA-04 — El admin revisa y completa la baja (bandeja y anonimización)

Objetivo: que el admin vea las solicitudes de baja con su fecha límite, complete la baja cuando no haya pedidos en curso (anonimizando los datos personales en un solo commit) o la posponga con motivo. Corresponde a la US de producto **US-BAJA-02**.
Branch: sugerida `feat/us-baja-04-bandeja-admin`, **sobre `main` con US-BAJA-02 mergeada** (no depende de 03). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + api) + frontend. Esfuerzo: L.

## Historia

COMO admin de Toscana
QUIERO ver las solicitudes de baja y completarlas cuando no haya nada abierto
PARA cumplir el plazo legal sin dejar pedidos ni pagos sin cliente.

## Fuente de verdad

- **Arquitectura (manda sobre este ODD):** https://claude.ai/artifact/AaKC3FDixoCFJ2q3MLXeTg (secciones 4 "Urgencia", 5 filas de admin, 7 "Anonimización al completar", 8, 9, 10 y 14 "US-BAJA-02").
- **Diseño UI/UX:** https://claude.ai/artifact/7dmw2PanyfFRkFMj8h34Cv (Pantalla 4, diálogos Completar baja y Posponer, "Pedidos de una cuenta borrada").
- US de producto: https://claude.ai/artifact/SfYu8NPwwouC2kBWreD9yX (US-BAJA-02, tabla "Qué se borra, qué se anonimiza y qué se conserva", casos T06-T10, T13-T15, T21, T22, T24).
- Decisiones de Gaspar (2026-12-19, vía principal-engineer): D2 5 días hábiles; **D3 conservar todos los comprobantes de pago en v1, también de pedidos no pagados**; **D4 tenant: anonimizar nombre y ciudad, conservar la fila**; D5 re-registro como cuenta nueva; **D6 sin cambios en CRM, pero sí borrar las consultas del formulario de contacto con ese mail al completar la baja**; D8 sin mails; D10 bloquear al completar si hay pedidos en curso.
- Código verificado en `main` (2d9243d), `backend/src/data/models.py`:
  - `users` (`email` único, `google_id`, nombres, `birthdate`, `phone`, `password_hash`); `tenants` (`name` NOT NULL, `city`, FK `users` con CASCADE).
  - `refresh_tokens`, `password_reset_tokens` (0030, FK CASCADE), `cart`, `cart_items`, `customer_addresses`, `order_idempotency_keys` (`user_id`).
  - `orders.customer_id`, `customer_name` (el portal guarda el email: `orders/router.py`, `customer_name=user.email`), `customer_phone`, `delivery_address` NOT NULL, `receipt_file`.
  - `order_delivery_links.revoked_reason` `String(20)`; `whatsapp_sends.phone` y `message` NOT NULL, ligados por `reference_kind`/`reference_id`.
  - `business_applications`: `first_name`, `last_name`, `dni`, `street_line_1`, `city` NOT NULL.
  - `leads` (formulario de contacto): `email` indexado, sin vínculo a `users`. `customers` (CRM): `name`, `phone`, sin email.
  - `invoices` / `invoice_items`: no se tocan.
- `backend/src/api/v1/admin/router.py`: `GET /admin/users` con `ListUsers`; approve/reject de `business_applications` (patrón a copiar). `frontend/src/app/admin/page.tsx`: tarjetas `AdminUsers`, `BusinessApplicationsAdmin`, `CouponsAdmin`, `LeadAdmin`.

## Specs

- S1. Dominio: urgencia calculada en el servidor (`normal`, `urgent` si faltan ≤ 2 días hábiles para `due_at`, `overdue` si pasó) y email enmascarado en el servidor (`g***@gmail.com`).
- S2. `GET /api/v1/admin/account-deletion-requests?status=pending`: lista ordenada por `due_at` con id, email enmascarado, rol, `requested_at`, `recoverable_until`, `due_at`, urgencia, códigos de pedidos en curso, último motivo de posponer y `total`; paginación estándar (`page`, `page_size`).
- S3. `POST .../{request_id}/complete` (admin), **un método de repositorio y un commit** con `SELECT ... FOR UPDATE`: ya `completed` → 200 con el mismo resultado; `cancelled` → 409; antes de `recoverable_until` → 422; con pedidos en curso → 422 `JSONResponse {detail, code: "active_orders", order_codes}`; si no, anonimiza (S4), `users.status = deleted`, solicitud `completed` con `completed_by`, evento `completed`.
- S4. Anonimización (arquitectura sección 7 + decisiones):
  - `users`: `email = deleted+<id>@invalid`; `google_id`, nombres, `birthdate`, `phone` y `password_hash` a NULL; `status = deleted`.
  - Borrar: `refresh_tokens`, `password_reset_tokens`, `cart`, `cart_items`, `customer_addresses`, `order_idempotency_keys` del usuario.
  - `business_applications`: `dni`, nombres, `street_line_1`, `city` a `''`; se conserva `status`.
  - `tenants`: `name = DELETED_TENANT_NAME` ("Negocio eliminado"), `city = NULL`; se conserva la fila (D4).
  - `orders` con `customer_id = user.id`: `customer_name = DELETED_CUSTOMER_NAME` ("Cliente eliminado"), `customer_phone = NULL`, `delivery_address = ''`. `receipt_file` y sus metadatos se conservan en todos los pedidos (D3), sin operaciones de archivo.
  - `order_delivery_links` de esos pedidos: revocar con `revoked_reason = 'account_deleted'`.
  - `whatsapp_sends` de esos pedidos: `phone` y `message` a `''`.
  - `leads` cuyo email coincide (sin distinguir mayúsculas ni espacios) con el email del usuario antes de anonimizar: borrar (D6).
  - No se tocan: `invoices`, `invoice_items`, `customers` (CRM), eventos de pedido. Los backups vencen solos.
- S5. `POST .../{request_id}/postpone` (admin): `reason` de 10 a 500 caracteres (si no, 422); agrega evento `postponed` con motivo y actor; no cambia estados. La UI avisa que el motivo no lleve datos personales.
- S6. `GET /admin/users` excluye `deleted`. Aprobar una `business_application` de un usuario no `active` → 409.
- S7. Todo detrás de `require_admin` (403 para el resto). Logs con `user_id` y `request_id`, nunca email.
- S8. Front (Pantalla 4): tarjeta "Bajas de cuenta" **primera** en `/admin`; contador "{n} bajas pendientes" (singular "1 baja pendiente") con `aria-live="polite"`; con 0, una línea "No hay bajas pendientes."; tabla en desktop y tarjetas apiladas debajo de `md`; badges Urgente (orange), Vencida (red), Pospuesta (gray) con texto; "Completar baja" con `aria-disabled` y motivo visible ligado por `aria-describedby` ("Tiene pedidos en curso: …" o "Se puede completar desde el {fecha}"), nunca `disabled` + tooltip; diálogo Completar (alertdialog, foco en Cancelar, sin escribir nada, "Pedida el {fecha}"); diálogo Posponer (Dialog común, Textarea 10-500 con contador sin `aria-live`). Éxito: toast "Baja completada." y la fila sale.
- S9. Pedidos de una cuenta borrada (PB4, cerrada): en v1 se ven con el texto "Cliente eliminado" de `orders.customer_name`, sin estilo especial ni dato extra del backend. El gris y el link quitado del diseño quedan fuera de alcance.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | domain | Urgencia y email enmascarado (S1) | `backend/src/domain/account_deletion.py`, `backend/tests/unit/domain/test_account_deletion.py` | US-BAJA-02 T1-T2 | Unit: `normal`/`urgent`/`overdue` en los bordes (3, 2 y 0 días hábiles; un día después de `due_at`); enmascarado de emails cortos, con subdominio y con `+` | pending |
| T2 | data | Listado de pendientes (S2) | `backend/src/data/repositories/sql_account_deletion_repository.py`, `backend/tests/integration/data/test_account_deletion_repository.py` | T1 | Integración: solo `pending`, ordenado por `due_at`, con códigos de pedidos en curso, último motivo de posponer y total; paginación | pending |
| T3 | data | `complete`: estado, bloqueos e idempotencia (S3) | ídem T2 | T2 | Integración: con pedido `preparing` → error con códigos y nada cambia (T08); antes de `recoverable_until` → error; `cancelled` → error; dos `complete` en paralelo → una ejecución y el mismo resultado (T09) | pending |
| T4 | data | `complete`: anonimización en el mismo commit (S4) | ídem T2, `backend/src/domain/account_deletion.py` (constantes `DELETED_CUSTOMER_NAME`, `DELETED_TENANT_NAME`) | T3 | Integración (T07, T13): **barrido**: después de completar, ninguna columna de texto de ninguna tabla contiene el email ni el teléfono del usuario, salvo `invoices`; facturas y comprobantes intactos; leads con el mismo email (otra capitalización) borrados y leads de otros intactos; `customers` intacto; excepción a mitad → nada cambia | pending |
| T5 | data | `postpone` (S5) | ídem T2 | T2 | Integración: agrega evento `postponed` con motivo y actor; la solicitud sigue `pending` | pending |
| T6 | api | Router admin: listar, completar, posponer (S2, S3, S5, S7) | `backend/src/api/v1/account_deletion/admin_router.py`, `schemas.py` (nuevos o extendidos), `backend/src/main.py`, `backend/tests/integration/api/test_account_deletion_admin_api.py` (nuevo), `backend/tests/integration/api/test_admin_rbac_matrix.py` | T3, T4, T5 | Integración: 200 lista con email enmascarado; completar 200, 200 idempotente, 409 cancelada, 422 `active_orders` con `order_codes`, 422 antes de `recoverable_until`; posponer con 9 caracteres o vacío → 422 (T10); customer y negocio → 403 en las tres rutas (T06); eventos sin email ni nombre (T14) | pending |
| T7 | api | `/admin/users` sin borrados y approve bloqueado (S6) | `backend/src/api/v1/admin/router.py`, `backend/src/domain/use_cases/list_users.py`, `backend/src/domain/use_cases/business_application.py`, `test_admin_business_applications_api.py`, test de `/admin/users` | T4 | Integración: un usuario `deleted` no aparece en `GET /admin/users`; aprobar la solicitud de negocio de un usuario `deactivated` o `deleted` → 409 | pending |
| T8 | frontend | Servicio y tipos de admin | `frontend/src/services/accountDeletionService.ts` (+ test), `frontend/src/types/accountDeletion.ts` | T6 | Vitest: `listPendingDeletions()`, `completeDeletion(id)`, `postponeDeletion(id, reason)`; 422 `active_orders` se mapea a un error tipado con los códigos | pending |
| T9 | frontend | Tarjeta "Bajas de cuenta" (S8) | `frontend/src/components/admin/AccountDeletionsAdmin.tsx` (+ test, nuevos), `frontend/src/app/admin/page.tsx` | T8 | Vitest (T21): con 0, 1 y vencidas: contador y singular correctos, badges con texto, email enmascarado; la tarjeta va antes de Usuarios; en mobile se ven las acciones | pending |
| T10 | frontend | Completar y posponer (S8) | `frontend/src/components/admin/AccountDeletionsAdmin.tsx` (o `CompleteDeletionDialog.tsx` y `PostponeDeletionDialog.tsx` nuevos) + tests | T9 | Vitest (T22): con pedidos en curso el botón tiene `aria-disabled` y el motivo visible con los códigos, sin llamar a la API; antes del plazo de gracia muestra "Se puede completar desde el …"; Completar: foco en Cancelar, toast y la fila sale; Posponer: error con menos de 10 caracteres y foco devuelto al campo | pending |
| T11 | e2e | Caso API completo y prueba en staging | `backend/e2e/cases.py` | T6, US-BAJA-03 T8 | e2e (T24): pedir → recuperar → pedir → completar, con sus eventos; checklist manual en staging anotado en el Log (pedir, intentar entrar, recuperar, volver a pedir, completar) | pending |

## DoD

- [ ] TDD por tarea; test de barrido de anonimización en verde.
- [ ] Ninguna operación de la baja toca `invoices` ni `invoice_items` (test).
- [ ] Backend y frontend verdes como en US-BAJA-02; Lighthouse del CI verde.
- [ ] Revisión de la tarjeta y los diálogos contra `DESIGN.md`.
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por US-BAJA-02** (repositorio y tablas). T11 usa el caso de US-BAJA-03.
- `admin/router.py`: sin PRs abiertos encima. `main.py`: #118, #120, #123, #126, #136, #139 y #140 también lo tocan (rebase).
- US-BAJA-05 (documentación) puede ir en el mismo ciclo.

## Preguntas abiertas

- Ninguna. PB4 cerrada (2026-12-19): en v1 "Cliente eliminado" se muestra solo como texto (el que queda en `orders.customer_name`), sin gris ni link quitado; el estilo del diseño queda fuera de alcance.

## Log

- L1 (2026-12-19): backlog creado por el Scrum Master. Agregado frente a la arquitectura: `password_hash` a NULL y borrar `password_reset_tokens` (llegaron con 0030), y borrar `leads` con el mismo email (D6 cerrada por Gaspar). D3 cerrada: se conservan todos los comprobantes, también de pedidos no pagados.
- L2 (2026-12-19): Gaspar aprobó las recomendaciones ("Sí, todo como recomendás", 04:01 UTC). PB4 cerrada: "Cliente eliminado" solo como texto en v1 (S9).
