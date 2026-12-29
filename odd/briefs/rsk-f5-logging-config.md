# Brief — F5: configuración de logging del backend (INFO visible)

Goal: los `logger.info` del backend salen, sin datos personales en la salida. Solo configuración de logging, 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `CAL-08` (`doing`). ODD: `odd/tasks/rsk-f5-logging-config.md`. Branch: `feature/rsk-f5-logging-config` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f5-logging-config.md` (S1–S5, D1–D3).
- `backend/src/main.py` (sin configuración de logging), `backend/src/data/payment_expiry_sweep.py:59` y `backend/src/api/v1/auth/google.py:191, 203` (INFO que hoy no salen), `backend/src/data/mail/resend.py:64-68` (email en el mensaje de error).

## Scope

1. Tests primero (rojos): tras configurar, un `logger.info` queda emitido (handler presente, nivel ≤ INFO en dev); las líneas de uvicorn no salen duplicadas.
2. Configuración única al arrancar: nivel + handler a stderr + formato con timestamp, nivel y logger. Nivel INFO en dev/prod, WARNING en tests por defecto, configurable por setting `LOG_LEVEL` en `backend/src/core/config.py`. Módulo `backend/src/core/logging_config.py` o en `main.py` (una sola llamada).
3. Inventario: `grep -rn 'logger\.' backend/src/` y clasificar cada mensaje; reemplazar los que incluyen email/token/`sub`/payload por un identificador no personal. Registrar el inventario en el Log del ODD.

## Do NOT

- No agregar request ID, access log ni `/ready` (eso es `CAL-12`, `proposed`).
- No bajar el nivel global para ocultar datos personales: se sanitizan los mensajes.
- No agregar dependencias (solo stdlib `logging`).
- No tocar `backend/src/data/mail/resend.py`: su log lo limpia F4 (GS-14).

## Gates

```bash
cd backend && uv run pytest -q tests/unit/test_logging_config.py
cd backend && uv run pytest -q
git diff --stat   # solo backend + Log del ODD
```

Expected: suite verde; INFO visible tras arrancar la app.
