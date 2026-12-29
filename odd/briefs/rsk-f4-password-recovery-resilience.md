# Brief — F4: recuperación de contraseña robusta a timeout de Resend

Goal: un timeout de red de Resend ya no da 500 ni revela si la cuenta existe; y `request_password_recovery.py` deja de importar `data` desde `domain`. Backend únicamente, 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `GS-14` (`doing`). ODD: `odd/tasks/rsk-f4-password-recovery-resilience.md`. Branch: `feature/rsk-f4-password-recovery-resilience` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f4-password-recovery-resilience.md` (S1–S5, D1–D3).
- `backend/src/data/mail/resend.py:54-61` (sin traducción de `httpx`), `backend/src/domain/use_cases/request_password_recovery.py:37-52` (lookup, revocación previa al envío, captura solo de `MailDeliveryError`), `request_password_recovery.py:10` (import `data.mail.templates` desde domain).
- US-MAIL-01 (`odd/tasks/us-mail-01-avisos-de-estado.md`) no está mergeada: este PR no depende de su outbox.

## Scope

1. Tests primero (rojos): transporte falso que lanza `httpx.ConnectTimeout` → `MailDeliveryError`; email conocido con Resend caído → 202 (no 500) y sin pérdida del link anterior según S2; email desconocido → 202 idéntico al conocido.
2. `resend.py`: traducir todo error de red de `httpx` (`ConnectTimeout`, `ReadTimeout`, `NetworkError`, `HTTPError`) a `MailDeliveryError`.
3. Use case/endpoint: respuesta indistinguible (202 genérico, sin diferencia de timing evidente en el mínimo seguro). Decisión envío fuera del request vs. 202 que enmascara el fallo: recomendación del ODD es fuera del request sin dependencia nueva; si se elige el mínimo síncrono, registrar la pérdida del link anterior en el Log.
4. Plantillas: mover `build_password_reset_email` a `domain` (o puerto de dominio) sin cambiar su salida; `request_password_recovery.py` sin import `data`.

## Do NOT

- No importar ni llamar al outbox de US-MAIL-01.
- No cambiar el cuerpo de la respuesta 202 actual salvo para igualarlo entre casos.
- No agregar dependencias.

## Gates

```bash
cd backend && uv run pytest -q tests/unit/data/ tests/integration/api/test_auth.py
cd backend && uv run pytest -q
cd backend && uv run ruff check src/domain/use_cases/request_password_recovery.py
git diff --stat   # solo backend + Log del ODD
```

Expected: suite verde; sin import `data` desde `domain` en el use case.
