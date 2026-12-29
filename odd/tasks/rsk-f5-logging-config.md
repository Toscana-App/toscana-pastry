# F5 — Configuración de logging del backend (INFO visible)

Objetivo: que los logs informativos del backend salgan, sin datos personales en la salida. Solo configuración de logging, sin request ID, sin access log y sin `/ready` (eso es la tarea `CAL-12`, `proposed`). Backend únicamente, un solo PR.
Baseline: `origin/main` @ `1580bf7a` (2026-12-29). Delta desde el commit comparado en el informe RSK: ninguno.
Kanvas: `CAL-08` (`doing`). Branch: `feature/rsk-f5-logging-config` sobre `origin/main`. Delivery: 1 PR, draft desde el primer commit.
Brief: `odd/briefs/rsk-f5-logging-config.md`.

## Estado actual (evidencia en origin/main)

- Sin configuración de logging en `backend/src/main.py` (ni `logging.basicConfig` ni handlers): el logger raíz queda en el nivel por defecto de Python (WARNING) sin handlers, así que todo `logger.info` se descarta.
- Mensajes INFO que hoy no salen: `backend/src/data/payment_expiry_sweep.py:59` (`payment-expiry-sweep: %d orders expired`), `backend/src/api/v1/auth/google.py:191, 203, 235` (sign-in/link con `user_id`, `sub`).
- Mensajes con datos personales que hay que revisar antes de subir el nivel (no solo los INFO):
  - `backend/src/data/mail/resend.py:64-68`: `logger.error("resend: failed to send ... to=%s", message.to)` — incluye el email del destinatario.
  - `backend/src/api/v1/auth/google.py:131, 150, 194, 199`: warnings con `exc`, `sub` (identificador de Google) y estado de identidad.
  - Inventario completo al implementar: `grep -rn 'logger\.' backend/src/` y clasificar cada mensaje por si incluye email, `user_id`, `sub`, token o payload.
- No hay niveles por módulo ni formato configurado; `Settings` (`backend/src/core/config.py`) no tiene setting de log.

## Specs

- **S1. Configuración única al arrancar.** Una llamada de configuración de logging (nivel + handler a stderr + formato con timestamp, nivel y nombre de logger) en el arranque de la app, antes de registrar las rutas. Un solo punto: `main.py` o un módulo `backend/src/core/logging_config.py` que se invoque desde `main.py`.
- **S2. Nivel por entorno.** Nivel INFO en `dev`/`prod`; WARNING en tests por defecto (que no se inunden), configurable por setting (`LOG_LEVEL`) sin código nuevo. No se usa `DEBUG` por defecto en ningún entorno.
- **S3. Sin datos personales.** Ningún mensaje que salga a nivel INFO/WARNING incluye email, token, contraseña ni payload de request/response. El caso `to=%s` de Resend se reemplaza por un identificador no personal (ej. hash o dominio, o simplemente el código de error). Inventario completo en el Log del implementador; un test de regresión puede verificar que el logger de Resend no emite el email.
- **S4. Sin tocar el resto.** No se agregan request ID, access log ni `/ready` (tarea `CAL-12`, `proposed`); no se cambia ningún mensaje de negocio salvo los que violan S3; no se agrega dependencia (solo stdlib `logging`).
- **S5. Tests.** Test unitario: tras la configuración, un `logger.info` del logger raíz queda emitido (handler presente, nivel ≤ INFO en dev). Test: el fallo de Resend no emite el email en el mensaje (si el implementador lo captura en un handler de captura).

## Decisiones

- **D1. Solo configuración de logging** (aprobada por el handoff). Request ID / access log / `/ready` separados en `CAL-12`.
- **D2. Handler a stderr** (recomendado): es lo que recogen los contenedores; alternativa `stdout` — decidir en el Log, sin cambiar el resto.
- **D3. Sanitizar mensajes en vez de bajar el nivel global** (recomendado): bajar el nivel a WARNING para no ver emails seguiría perdiendo el INFO útil que motiva el hallazgo.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: ODD + brief | `odd/tasks/rsk-f5-logging-config.md`, `odd/briefs/rsk-f5-logging-config.md` | — | Archivos contra baseline `1580bf7a`; Kanvas `CAL-08` en `doing` | Status: DONE [creado 2026-12-29] |
| T1 | Tests rojos (primero) | `backend/tests/unit/core/` | — | Sin tocar producción: tras configurar, un `logger.info` queda emitido a nivel INFO; el mensaje de error de Resend no incluye el email | Status: OPEN |
| T2 | Configuración + sanitización | `backend/src/main.py`, `backend/src/core/logging_config.py` (nuevo, si aplica), `backend/src/core/config.py`, mensajes que violan S3 (`resend.py`, `google.py`) | T1 | T1 verde; suite backend verde; `grep -rn 'logger\.'` revisado y clasificado en el Log | Status: OPEN |

## Status

- Baseline: `origin/main` @ `1580bf7a` (2026-12-29).
- Delivery: un PR `feature/rsk-f5-logging-config`, draft desde el primer commit. No mergear sin OK de Gaspar.
- Parallelismo: F5 no toca archivos de pago ni de frontend; corre en paralelo con F1–F4 y F6.

## Log

- L1 (2026-12-29): hallazgo auditado en runtime por el informe y confirmado en código: sin configuración de logging en `main.py`; INFO existentes en `payment_expiry_sweep.py:59` y `google.py:191, 203`; email en `resend.py:64-68`. ODD y brief creados; Kanvas `CAL-08` en `doing`.
