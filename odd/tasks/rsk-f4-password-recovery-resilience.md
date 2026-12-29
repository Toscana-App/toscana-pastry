# F4 — Recuperación de contraseña robusta a un timeout de Resend

Objetivo: que un fallo de red de Resend deje de terminar en 500 y de revelar si la cuenta existe, sin depender de US-MAIL-01. Backend únicamente, un solo PR. Incluye corregir el import `domain → data`.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `GS-14` (`doing`). Branch: `feature/rsk-f4-password-recovery-resilience` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f4-password-recovery-resilience.md`.

## Estado actual (evidencia en origin/main)

- `backend/src/data/mail/resend.py:54-61` (`ResendEmailSender.send`): hace el POST con `httpx.AsyncClient` y solo traduce el `response.status_code` (l. 62-...); un `httpx.ConnectTimeout`/`HTTPError` de red escapa sin convertir a `MailDeliveryError`.
- `backend/src/domain/use_cases/request_password_recovery.py:44-52`: revoca el token anterior (`revoke_active_tokens`, l. 44-46) y solo entonces envía; captura solo `MailDeliveryError` (l. 49-52). Si el envío falla por red, el use case propaga la excepción → 500, y el link anterior ya fue invalidado: el usuario queda sin link.
- Enumeración: el lookup `find_by_email` (l. 37-39) precede al envío; una cuenta inexistente responde 202 sin esperar a Resend y una existente sí espera (y puede dar 500). La diferencia de respuesta y de timing revela existencia.
- Import de capa: `request_password_recovery.py:10` importa `from data.mail.templates import build_password_reset_email` desde el dominio — la única violación de la regla de capas que Ruff marca (TID251). Las plantillas deben migrar a `domain` (o a un puerto de dominio) sin cambiar su salida.
- US-MAIL-01 (`odd/tasks/us-mail-01-avisos-de-estado.md`) no está mergeada: el outbox no existe en `main`. Este PR no puede depender de él.

## Specs

- **S1. Traducción de errores de red.** Todo error de red de `httpx` (`ConnectTimeout`, `ReadTimeout`, `NetworkError`, `HTTPError` base) en `ResendEmailSender.send` se traduce a `MailDeliveryError` (dominio). Los errores HTTP ya traducidos (status no 2xx) no cambian.
- **S2. Respuesta indistinguible.** El endpoint de recuperación responde 202 con el mismo cuerpo para cuenta conocida y desconocida, y sin 500 por fallo de red. El mínimo seguro (recomendado): no esperar al envío en el request para el caso conocido — el envío se despacha fuera del request sin cambiar el contrato de respuesta; si el envío falla, el error se registra y el token anterior no se revoca hasta confirmar el envío (o el token anterior queda válido hasta que el nuevo se entregue). Trade-off explícito: enviar fuera del request introduce trabajo en background en el mismo proceso (sin dependencia nueva); si Gaspar prefiere el envío síncrono, la alternativa mínima es mantener el orden revoke→send pero con la traducción de S1 y un 202 genérico que enmascare el fallo, aceptando que el link anterior se perdió. Decidir en el Log; la recomendación es la primera opción.
- **S3. Sin dependencia de US-MAIL-01.** Ningún import ni llamada al outbox. Si US-MAIL-01 está en `main` al implementar, no se refactoriza el envío a su favor: se deja el seam (un puerto de envío en el dominio) para que esa US lo adopte después.
- **S4. Import de capa.** `build_password_reset_email` se mueve a `domain` (o se expone vía puerto de dominio); `request_password_recovery.py` deja de importar `data`. Las plantillas no cambian de contenido ni de salida.
- **S5. Tests rojos primero.** Test del adaptador con transporte falso que lanza `httpx.ConnectTimeout` → espera `MailDeliveryError`. Test de integración: Resend caído + email conocido → 202 (no 500) y el link anterior sigue válido o el nuevo queda registrado según S2; email desconocido → 202 idéntico.

## Decisiones

- **D1. Traducción de red + respuesta indistinguible como mínimo** (propuesta del informe, aprobada por el pedido de F4). No se absorbe US-MAIL-01.
- **D2. Envío fuera del request vs. 202 que enmascara el fallo.** Pendiente de OK de Gaspar; recomendación: envío fuera del request sin dependencia nueva (trade-off en S2). Si Gaspar prefiere el mínimo síncrono, se documenta la pérdida del link anterior en el Log y se acepta como límite conocido.
- **D3. Plantillas a `domain`** (recomendado). Alternativa: puerto de dominio que devuelve el HTML — más trabajo, mismo resultado; el implementador elige y deja la elección en el Log.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f4-password-recovery-resilience.md`, `odd/briefs/rsk-f4-password-recovery-resilience.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `GS-14` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/unit/data/` (adaptador), integración de recuperación | — | Sin tocar producción: `ConnectTimeout` → `MailDeliveryError`; email conocido con Resend caído → 202, no 500 | Status: OPEN |
| T2 | Adaptador + use case | `backend/src/data/mail/resend.py`, `backend/src/domain/use_cases/request_password_recovery.py`, endpoint de recuperación si hace falta (orquestación) | T1 | T1 verde; la respuesta no distingue cuenta conocida/desconocida; suite backend verde | Status: OPEN |
| T3 | Import de capa | `backend/src/domain/` (plantillas o puerto), `backend/src/domain/use_cases/request_password_recovery.py` | T2 | Sin import `data` desde `domain` (Ruff TID251 limpio en el archivo); salida de la plantilla idéntica | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f4-password-recovery-resilience`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Parallelismo: F4 no toca archivos de pago; corre en paralelo con F1, F2, F3, F5 y F6.

## Log

- L1 (2026-12-29): hallazgo auditado: sin traducción de `httpx` en `resend.py:54-61`, revocación previa al envío y captura solo de `MailDeliveryError` en `request_password_recovery.py:44-52`, import `data` en l. 10. US-MAIL-01 no mergeada. ODD y brief creados; Kanvas `GS-14` en `doing`.
