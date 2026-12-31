# F4 — Recuperación de contraseña robusta a un timeout de Resend

Objetivo: que un fallo de red de Resend deje de terminar en 500 y de revelar si la cuenta existe, sin depender de US-MAIL-01. Backend únicamente, un solo PR. Incluye corregir el import `domain → data`.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `GS-14` (`doing`). Branch: `feature/rsk-f4-password-recovery-resilience` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f4-password-recovery-resilience.md`.

## Estado actual (evidencia en origin/main)

- `backend/src/data/mail/resend.py:54-61` (`ResendEmailSender.send`): hace el POST con `httpx.AsyncClient` y solo traduce el `response.status_code` (l. 62-...); un `httpx.ConnectTimeout`/`HTTPError` de red escapa sin convertir a `MailDeliveryError`.
- `backend/src/domain/use_cases/request_password_recovery.py:44-52`: revoca el token anterior (`revoke_for_user`, l. 44-46) y solo entonces envía; captura solo `MailDeliveryError` (l. 49-52). Si el envío falla por red, el use case propaga la excepción → 500, y el link anterior ya fue invalidado: el usuario queda sin link.
- Enumeración: el lookup `get_by_email` (l. 37-39) precede al envío; una cuenta inexistente responde 202 sin esperar a Resend y una existente sí espera (y puede dar 500). La diferencia de respuesta y de timing revela existencia.
- Import de capa: `request_password_recovery.py:10` importa `from data.mail.templates import build_password_reset_email` desde el dominio — la única violación de la regla de capas que Ruff marca (TID251). Las plantillas deben migrar a `domain` (o a un puerto de dominio) sin cambiar su salida.
- US-MAIL-01 (`odd/tasks/us-mail-01-avisos-de-estado.md`) no está mergeada: el outbox no existe en `main`. Este PR no puede depender de él.

## Specs

- **S1. Traducción de errores de red.** Todo error de red de `httpx` (`ConnectTimeout`, `ReadTimeout`, `NetworkError`, `HTTPError` base) en `ResendEmailSender.send` se traduce a `MailDeliveryError` (dominio). Los errores HTTP ya traducidos (status no 2xx) no cambian.
- **S2. Respuesta indistinguible.** 202 con el mismo cuerpo para cuenta conocida y desconocida, sin esperar a Resend: el envío corre después de responder, en el mismo proceso y sin dependencia nueva. La tarea abre su propia sesión de base: no usa la del request. Orden: crear token nuevo → enviar → revocar los anteriores solo si el envío salió bien, sin revocar el nuevo (`revoke_for_user` hoy revoca todos: hace falta excluirlo). `is_configured` se controla **antes** de buscar al usuario: hoy, sin proveedor, una cuenta conocida da 503 y una desconocida 202. Límite aceptado: si el proceso se reinicia en el medio, ese mail se pierde y el usuario lo pide de nuevo; el outbox de US-MAIL-01 lo resolverá.
- **S3. Sin dependencia de US-MAIL-01.** Ningún import ni llamada al outbox. Si US-MAIL-01 está en `main` al implementar, no se refactoriza el envío a su favor: se deja el seam (un puerto de envío en el dominio) para que esa US lo adopte después.
- **S4. Import de capa.** `build_password_reset_email` se mueve a `domain` (o se expone vía puerto de dominio); `request_password_recovery.py` deja de importar `data`. Las plantillas no cambian de contenido ni de salida.
- **S5. Tests rojos primero.** `ConnectTimeout` → `MailDeliveryError`; Resend caído + email conocido → 202 y el link anterior sigue sirviendo; envío correcto → el anterior deja de servir y el nuevo sirve; el request no espera al envío (sender que bloquea); sin proveedor → 503 para ambos emails; el log de `resend.py` no contiene el email del destinatario.

- **S6. Un reset anula todos los enlaces.** Con S2 pueden convivir dos enlaces vigentes (p. ej. un `ReadTimeout` después de que Resend aceptó el mail). `ResetPassword` revoca los demás tokens del usuario al cambiar la contraseña; hoy `consume` solo gasta el usado.
- **S7. Pedidos simultáneos.** Un envío que termina tarde no revoca un enlace más nuevo: se revocan solo los creados antes que el propio.

## Decisiones

- **D1. Traducción de red + respuesta indistinguible como mínimo** (propuesta del informe, aprobada por el pedido de F4). No se absorbe US-MAIL-01.
- **D2. Envío fuera del request** (aprobado por Gaspar, 2026-12-29). Alternativa descartada: envío síncrono con 202 que enmascara el fallo; mantiene la diferencia de tiempo y pierde el link anterior.
- **D3. Plantillas a `domain`** (recomendado). Alternativa: puerto de dominio que devuelve el HTML — más trabajo, mismo resultado; el implementador elige y deja la elección en el Log.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f4-password-recovery-resilience.md`, `odd/briefs/rsk-f4-password-recovery-resilience.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `GS-14` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/unit/data/` (adaptador), integración de recuperación | — | Sin tocar producción: `ConnectTimeout` → `MailDeliveryError`; email conocido con Resend caído → 202, no 500 | Status: DONE |
| T2 | Adaptador + use case | `backend/src/data/mail/resend.py`, `backend/src/domain/use_cases/request_password_recovery.py`, endpoint de recuperación si hace falta (orquestación) | T1 | T1 verde; la respuesta no distingue cuenta conocida/desconocida; suite backend verde | Status: DONE (S1/S2/S6/S7 en PR #261) |
| T3 | Import de capa | `backend/src/domain/` (plantillas o puerto), `backend/src/domain/use_cases/request_password_recovery.py` | T2 | Sin import `data` desde `domain` (Ruff TID251 limpio en el archivo); salida de la plantilla idéntica | Status: DONE (builder inyectado por constructor) |
| T4 | Docs | `docs/specs/p01_auth.md`, `docs/auth/README.md`, `docs/architecture/README.md`, este Log | T2 | RF-P1-16/17 actualizados; deuda de import de capas retirada | Status: DONE |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f4-password-recovery-resilience`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Parallelismo: F4 no toca archivos de pago; corre en paralelo con F1, F2, F3, F5 y F6.

## Log

- L1 (2026-12-29): hallazgo auditado: sin traducción de `httpx` en `resend.py:54-61`, revocación previa al envío y captura solo de `MailDeliveryError` en `request_password_recovery.py:44-52`, import `data` en l. 10. US-MAIL-01 no mergeada. ODD y brief creados; Kanvas `GS-14` en `doing`.
- L2 (2026-12-29, revisión de Hermesito): D2 cerrada. Agregado: 503 solo para cuentas conocidas cuando no hay proveedor (otra vía de enumeración) y la limpieza del email en el log de Resend, que pasa de F5 a F4 para que no choquen.
- L3 (2026-12-31, Hermesito): baseline actualizado a `origin/main` @ `81444a2f`. El email del destinatario ya salió del log de `resend.py` (PR #260). Agregados S6 y S7, consecuencias de S2. Gaspar aprobó el despacho en el chat.
- L4 (2026-12-31, backend-developer): S1 (httpx → MailDeliveryError, 20480008), S4 (builder inyectado), S2 (BackgroundTasks + sesión propia, crear→enviar→revocar), S6 (reset anula otros links) y S7 (corte `created_before`) implementados con tests rojos primero; 11 tests nuevos verdes, 74 en el conjunto de auth/mail. PR #261 draft. Sin migración: `password_reset_tokens.created_at` ya existía.
