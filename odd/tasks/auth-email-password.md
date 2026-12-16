# Auth email/password — backend

Estado: **en curso**. Rama `feature/auth-email-password` (apilada sobre `feature/auth-login-guard-google-link`, PR #169).

Objetivo: sumar auth por email+password (registro público, login, recuperación y reset) a la auth Google existente, con argon2id, mail transaccional por Resend y protección contra fuerza bruta.
Branch: `feature/auth-email-password`. Delivery: ask-on-risk. Runners: `uv run pytest -q`.
Capas: backend. Esfuerzo: L.

## Historia

COMO dueña de Pastelería Toscana
QUIERO que mis clientas puedan registrarse e iniciar sesión con email y contraseña además de Google
PARA que quienes no usan Google (o prefieren no dar su identidad) tengan una vía legítima de propiedad del email, y cierre el hueco del login sin credencial.

## Fuente de verdad

- Aprobación de Gaspar (2026-12-16): 2 deps (argon2-cffi + Resend vía httpx, **sin** aiosmtplib), registro público con rol `customer`, WIP de link_pending absorbido al PR frontend, 2 PRs (backend + frontend).
- `docs/specs/security.md` §10 (argon2id obligatorio si entra password), §5 (tokens solo como hash SHA-256 ≥256 bits), §11 (rate limiting).
- `docs/specs/p01_auth.md` (UC-06/07 Google, RF-P1-08..13).
- Código verificado en `origin/feature/auth-login-guard-google-link`:
  - `api/v1/auth/router.py`: `POST /auth/login` = bootstrap sin credencial gated a dev/test (`require_dev_environment` → 404 en prod, RF-P1-13). `auth_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=120)` por IP sobre todo el router.
  - `domain/auth/sessions.py`: `start_session`/`rotate_session`/`end_session` (families + jti + `revoked_at`) → **reutilizado, no se toca**.
  - `domain/auth/logic.py`: PyJWT HS256, claims `type: access|refresh`, secretos separados → **reutilizado**.
  - `api/v1/auth/cookies.py`: cookies httpOnly/Secure/Strict → **reutilizado**.
  - `domain/repositories.py`: `UserRepository` (ABC), `RefreshTokenRepository` (ABC) → se extienden.
  - `data/models.py`: `UserORM` **sin** `password_hash`; `RefreshTokenORM` (jti PK, family_id, revoked_at) → patrón para `PasswordResetTokenORM`.
  - `core/config.py`: `PUBLIC_APP_URL` (default `http://localhost:3000`) → base del link de reset.
  - `api/v1/rate_limit.py`: `SlidingWindowRateLimiter` (in-memory) → reutilizado para fuerza bruta.
  - `migrations/`: estilo = sección portable (SQLite, `IF NOT EXISTS`) + sección postgres-only + downgrade comentado. En main va hasta 0032; 0027–0029 viven en ramas abiertas → **0030 es libre y seguro**.
  - Mail: el backend **no envía mails hoy** (diseño previsto en skill `hosting-amplify-openship`: módulo mail desacoplado del proveedor).

## Decisiones

- **D1. Hash**: argon2id vía `argon2-cffi` (`PasswordHasher` defaults: time=3, memory=64 MiB, parallelism=4 — estándar de la lib, sin tuneo propio). Verificación en tiempo constante (propio de la lib). **Rehash transparente**: tras `verify` exitoso, si `check_needs_rehash(stored)` → actualizar `users.password_hash` (sin re-login). D1 en `domain/auth/passwords.py` (pure: `hash_password`, `verify_password`, `validate_password`, `DUMMY_HASH`).
- **D2. Política de password**: 8..72 chars. Mensajes en español. Rechazo = 422 (validación) en register/reset. → Refinada por `odd/tasks/password-strength-zxcvbn.md` (fortaleza zxcvbn en dos capas: cliente ≥3 / servidor ≥2, 2026-12-16).
- **D3. Registro público**: `POST /auth/register` crea cuenta con rol **`customer`** siempre. `negocio`/`admin` solo a nivel de datos (decisión Gaspar). No crea tenant ni business_application (onboarding sigue siendo flujo aparte). Email ya registrado → **400** `{code: email_already_registered}` (única vía donde se revela existencia; login/recovery son genéricos).
- **D4. Login**: `POST /auth/login` con `{email, password}` **se suma** al endpoint existente: con `password` → verificación argon2id (todos los ambientes); sin `password` → bootstrap dev legacy (RF-P1-13, gate #169 intacto: 404 en prod, se conserva para el workflow local y los 54 tests existentes). 401 genérico `"Email o contraseña incorrectos"` para: email inexistente, password mal, o usuario sin password (cuenta solo-Google). **Iguala timing**: email inexistente → `verify` contra `DUMMY_HASH` precomputado.
- **D5. Recuperación**: `POST /auth/password-recovery` `{email}` → **202** `{sent: true}` SIEMPRE (anti-enumeración) si el mail está configurado. Internamente: existe el user → token `secrets.token_urlsafe(32)`, almacenado **solo como SHA-256 hex** (security §5), TTL 3600 s, single-use (`consumed_at`) en tabla `password_reset_tokens` → mail Resend con link `{PUBLIC_APP_URL}/recuperar?token=*** Email inexistente → 202 sin mail (log). Mail **sin configurar** (`RESEND_API_KEY` vacío) → **503** `{code: mail_not_configured}` (estado global, no revela nada). Falla de entrega con mail configurado → log + 202 (best-effort, retry del usuario).
- **D6. Reset**: `POST /auth/reset-password` `{token, new_password}` → 200 `{reset: true}`; token inválido/expirado/usado → **400** `{code: invalid_token}` (genérico, sin distinguir). Éxito → nuevo hash + **revoca todas las familias de sesión del user** (primitiva nueva de repo; cambio de password invalida sesiones viejas).
- **D7. Mail = Resend REST vía `httpx` existente** (cero deps nuevas de transporte; la aprobación de aiosmtplib queda anulada por esta decisión — menos superficie). Puerto en `domain/email.py`: dataclass `EmailMessage(to, subject, text, html)`, `Protocol EmailSender.send(msg)`, excepciones `MailNotConfiguredError`/`MailDeliveryError`. Adapter en `data/mail/resend.py`: `POST {RESEND_API_BASE}/emails` con `Authorization: Bearer {RESEND_API_KEY}`. Config: `RESEND_API_KEY` (default ""), `RESEND_API_BASE` (default `https://api.resend.com`), `EMAILS_FROM_EMAIL` (default `"Pastelería Toscana <onboarding@resend.dev>"`). En `ENVIRONMENT=dev` sin clave → el adapter **loguea** el mensaje (para testear el flujo local).
- **D8. Fuerza bruta**: `SlidingWindowRateLimiter(max_requests=5, window_seconds=300)` **por `email.lower()|ip`**, incrementado **solo en fallo** de login (dentro del handler). Supera el límite → 429 + header `Retry-After`. Coexiste con el límite global 30/120 s por IP del router.
- **D9. Plantilla de reset**: texto plano + HTML simple, es-AR, marca "Pastelería Toscana", CTA "Restablecer contraseña", link, TTL 1 h, sin layout pesado (RNF-P1-04). En `data/mail/templates.py`.
- **D10. Migración 0030** (`0030_password_auth.sql`, estilo 0024):
  ```sql
  -- === upgrade (portable) ===
  ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR;
  CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id VARCHAR PRIMARY KEY,
    user_id VARCHAR NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    consumed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL
  );
  CREATE INDEX IF NOT EXISTS idx_prt_user ON password_reset_tokens(user_id);
  -- === upgrade (postgres only) ===  (nada)
  -- === downgrade (commented) ===
  ```
  (`password_reset_tokens` **fuera de RLS** a propósito, mismo criterio que `users`/`refresh_tokens`/`google_nonces` — security §12: se lee antes del contexto autenticado.)
- **D11. Repos**: `UserRepository.set_password_hash(user_id, hash)`; `RefreshTokenRepository.revoke_all_for_user(user_id)`; nuevo `PasswordResetTokenRepository` (ABC en `domain/repositories.py`, impl SQL en `data/repositories/`) con `create(user_id, token_hash, ttl)`, `consume(token_hash) -> user_id | None` (single-use: `UPDATE ... SET consumed_at=now WHERE token_hash=? AND consumed_at IS NULL AND expires_at > now` + verificar cambios), `revoke_for_user(user_id)`. Decisiones en use case, primitivas en repo (regla Gaspar: cero lógica de negocio en SQL).
- **D12. Schemas** (`api/v1/auth/schemas.py`, Pydantic v2 estricto): `LoginRequest{email: EmailStr, password: str(min_length=1)}`, `RegisterRequest{email, password(min 8 max 72), first_name: str | None}`, `RecoveryRequest{email}`, `ResetRequest{token: str(min 16), new_password(min 8 max 72)}`, `Message{sent|reset: bool}`. Se **elimina** `AuthRequest` (email?/google_id? — solo lo usaba el bootstrap de dev). `AuthResponse`/`UserInfo` no cambian.

## Specs (fan-out)

- S1. `p01_auth.md`: UC-08/09/10, RF-P1-14..18, RF-P1-13 marcada superada, tareas, UI (login con password, /registro, /recuperar).
- S2. `api_endpoints.md`: filas de register/login/recovery/reset en auth, tabla de rate limits, allow-list público.
- S3. `security.md` §10 (decisión v1 actualizada: auth por contraseña implementada con argon2id) + §11 (filas de rate limit).
- S4. `master_plan.md`: mención en Fase 5 (portal self-service).
- S5. `legal_privacy_policy.md`: contraseña hasheada argon2id, link de reset 1 h de un solo uso.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T0 | docs | ODD + fan-out S1–S5 + kanvas GS-05/06 | `odd/tasks/auth-email-password.md`, `docs/specs/*`, `kanvas.json` | — | Specs consistentes con las Decisiones | done |
| T1 | backend | Deps: `argon2-cffi` en `pyproject.toml` + `uv lock` | `backend/pyproject.toml`, `uv.lock` | — | `uv sync --frozen` verde | pending |
| T2 | backend | Migración 0030 + ORM + campos en modelos | `backend/migrations/0030_password_auth.sql`, `data/models.py`, `domain/models.py` | — | Test de migración estilo 0024 (SQLite portable) verde | pending |
| T3 | backend | Hash/policy/reset-token en dominio puro | `domain/auth/passwords.py`, `domain/auth/reset_tokens.py`, `domain/repositories.py` | T2 | Unit: hash/verify/rehash, policy 7/8/72/73, token single-use | pending |
| T4 | backend | Puerto mail + adapter Resend + plantilla + config | `domain/email.py`, `data/mail/resend.py`, `data/mail/templates.py`, `core/config.py` | — | Unit: adapter con httpx fake; sin clave → MailNotConfiguredError; dev logea | pending |
| T5 | backend | Use cases: register, login-password, recovery, reset | `domain/use_cases/register_user.py`, `authenticate_with_password.py`, `request_password_recovery.py`, `reset_password.py`, `data/repositories/*` | T3, T4 | Unit por use case con repos fakes | pending |
| T6 | backend | Endpoints + schemas + fuerza bruta + repos DI | `api/v1/auth/router.py`, `schemas.py`, `dependencies.py` (o `auth/dependencies.py`) | T5 | Integración: register 201/400/422; login 200/401/429; recovery 202/503; reset 200/400/replay/expire; sesiones revocadas | pending |
| T7 | backend (test) | Reemplazo del gate de dev + suite completa | `tests/integration/api/test_auth_login_dev_gate.py` → tests de password; suite | T6 | `uv run pytest -q` verde completo | pending |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` verde.
- [ ] Sin contraseñas ni tokens en logs; error 401/400 genérico (sin revelar existencia).
- [ ] Migración idempotente (`IF NOT EXISTS`) y test portable.
- [ ] Log actualizado + kanvas note.
- [ ] PR draft, CI verde. El merge lo hace Gaspar.

## Dependencias

- Apilada sobre PR #169 (gate prod + google link): este PR **supera** el gate (login sin credencial) y **conserva** `POST /auth/google/link`. Si #169 no mergea primero, rebasear.
- Frontend (PR aparte, rama `feature/auth-email-password-frontend`, sobre la misma base): depende de este PR para endpoints.
- Config prod: `RESEND_API_KEY` + dominio verificado en Resend = paso humano (infra). Hasta entonces recovery/reset responden 503 estable (degradación honesta).
- Fortaleza de password: spec `odd/tasks/password-strength-zxcvbn.md` — la capa servidor (T1-T3) viaja en este PR; la dep `zxcvbn` (PyPI) está pendiente de aprobación de Gaspar.

## Log

- 2026-12-16: ODD aprobado por Gaspar. Decidido: registro público `customer`, Resend vía httpx (aiosmtplib descartada), WIP de link_pending → PR frontend.
- 2026-12-16: T0 done — ODD + fan-out de specs + kanvas GS-05/GS-06.
