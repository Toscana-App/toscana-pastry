# US-SEC-02 — Configuración fail-closed y rol de app

Objetivo: que la API no arranque en producción con secretos débiles, sin `DATABASE_URL` o conectada con un rol que saltea RLS, y que no loguee SQL ni publique `/docs`.
Branch: sugerida `fix/us-sec-02-config-fail-closed`, **sobre `main` con PR #110 mergeado**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: backend + db (migración) + infra (CI) + docs. Esfuerzo: M.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que la API se niegue a arrancar en producción con una configuración insegura
PARA que un olvido en el `.env` no deje la base expuesta ni RLS sin efecto.

## Fuente de verdad

- Diseño: G2 y US-SEC-02 (hallazgos #8, #5, #24, A3). Decisión D2.
- Doble check: "A ajustar" (choca con PR #110, chequeo de rol en la capa equivocada, la migración no borra la password placeholder).
- `docs/specs/security.md` §3 (nombra el rol `dh_app`; el real es `toscana_app`) y §4.
- Código verificado en `main`:
  - `backend/src/core/config.py`: `ENVIRONMENT` default `"dev"`; `validate_for_startup` ya rechaza en `prod` los secretos dev, `REFRESH_SECRET_KEY == SECRET_KEY` y la falta de `MP_WEBHOOK_SECRET`/`AFRELAY_*`. Falta el mínimo de 32 bytes y `DATABASE_URL` obligatorio.
  - `backend/src/data/db.py`: `DATABASE_URL` con default `postgres:password`, `create_async_engine(..., echo=True)`, `init_db` con DDL.
  - `backend/src/main.py`: `lifespan` llama `validate_for_startup()` e `init_db(Base)`; `FastAPI(...)` con `/docs` por defecto.
  - `backend/tests/unit/test_startup_config.py::test_environment_defaults_to_dev` afirma `"dev"`.
  - `backend/migrations/0018_rls_role_policies.sql:21` crea `toscana_app` con `PASSWORD 'toscana_app_password'`; `:28` da `CREATE ON SCHEMA public`. Última migración: `0026`.
- PR #110 (abierto) toca `core/config.py`, `data/db.py` y `main.py`, y crea `build_engine(...)` en `data/db.py`.

## Specs

- S1. `ENVIRONMENT` default `prod`; desarrollo, tests, e2e y CI ponen `dev` explícito (D2).
- S2. En `prod`: `SECRET_KEY` y `REFRESH_SECRET_KEY` de al menos `MIN_SECRET_BYTES` (32) bytes; `DATABASE_URL` obligatorio y leído desde `Settings`; `FORWARDED_ALLOW_IPS=*` impide arrancar.
- S3. `echo` del engine sale de `settings.DB_ECHO` (default `false`), sobre `build_engine(settings.DATABASE_URL, echo=settings.DB_ECHO)` de #110.
- S4. En `prod` no corre `init_db` (el esquema lo aplican las migraciones).
- S5. En `prod`, `docs_url`, `redoc_url` y `openapi_url` en `None`.
- S6. En `prod`, el arranque se corta si `current_user` es superuser o `BYPASSRLS`. La consulta vive en `data/db.py` (`assert_restricted_role(engine)`); el `lifespan` solo la llama.
- S7. Migración nueva: `REVOKE CREATE ON SCHEMA public FROM toscana_app`, crear el rol sin password si no existe y `ALTER ROLE toscana_app WITH PASSWORD NULL`. El `ALTER ROLE ... PASSWORD :'app_password'` va solo en el runbook. Se corrige el comentario de 0018 sin cambiar su SQL.
- S8. Docs: `security.md` §3 (rol `toscana_app`) y §4 (runbook de deploy, sin placeholder); `backend/.env.example` con `ENVIRONMENT=dev`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | infra/test | `ENVIRONMENT=dev` explícito en tests, e2e, CI y ejemplo de env | `backend/tests/conftest.py` (o `pytest.ini`), `backend/e2e/run.py`, `.github/workflows/ci.yml` (job `backend`), `backend/.env.example` | PR #110 mergeado | Suite y e2e verdes sin `ENVIRONMENT` en el entorno de la máquina | done |
| T2 | backend | Default `prod` (S1): primero cambiar `test_environment_defaults_to_dev` a `== "prod"` (rojo), después `config.py` | `core/config.py`, `tests/unit/test_startup_config.py` | T1 | Test rojo observado y luego verde | done |
| T3 | backend | Validación de arranque (S2) con `MIN_SECRET_BYTES` como constante | `core/config.py`, `tests/unit/test_startup_config.py` | T2 | Unit por caso: secreto corto, `DATABASE_URL` ausente, `FORWARDED_ALLOW_IPS=*` → `RuntimeError`; caso válido arranca | done |
| T4 | backend (data) | `DATABASE_URL` y `DB_ECHO` desde `Settings` sobre `build_engine` (S3) | `core/config.py`, `data/db.py` | T3 | Test: el engine se crea con `echo=False` por default y con `True` si `DB_ECHO=true` | done |
| T5 | backend | `init_db` solo fuera de `prod` (S4) | `main.py` | T2 | Test del `lifespan`: en `prod` no llama a `init_db` | done |
| T6 | backend | `/docs`, `/redoc`, `/openapi.json` cerrados en `prod` (S5) | `main.py` | T2 | Test: `GET /openapi.json` → 404 en `prod`, 200 en `dev` | done |
| T7 | backend (data) | `assert_restricted_role(engine)` en `data/db.py`, llamada desde el `lifespan` en `prod` (S6) | `data/db.py`, `main.py`, `tests/integration/test_rls_policies.py` o test nuevo | T4 | Integración: conectado como `toscana_app` pasa; como `postgres` (superuser) corta el arranque con mensaje claro | done |
| T8 | db | Migración `NNNN_restrict_app_role.sql` (S7). Número tomado de `main` al implementar (hoy sería 0027) | `backend/migrations/`, comentario de `0018_rls_role_policies.sql` | — | Cabecera con propósito, `-- Upgrade`, `-- Downgrade` comentado y "se aplica a mano en producción como superuser"; idempotente donde 0018 ya corrió | done |
| T9 | docs | Runbook y specs (S8) | `docs/specs/security.md` §3 y §4, `backend/.env.example` | T8 | §3 nombra `toscana_app`; §4 tiene el `ALTER ROLE ... PASSWORD` desde un secreto y apuntar `DATABASE_URL` al rol | blocked (D1) |

## DoD

- [ ] TDD por tarea (T2, T3, T4, T5, T6, T7 con test rojo primero).
- [ ] `uv run pytest -q` y `python backend/e2e/run.py` verdes.
- [ ] Sin `os.getenv` nuevo fuera de `core/config.py`; sin números mágicos.
- [ ] Ningún SQL en `main.py` (el chequeo de rol vive en `data/db.py`).
- [ ] Migración con la convención de `backend/migrations/`; la password no aparece en ningún `.sql`.
- [ ] `security.md` §3 y §4 actualizados.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por PR #110** (mismos archivos): implementar después de su merge.
- Parcial por D1: aplicar el runbook en producción y apuntar `DATABASE_URL` a `toscana_app` requiere saber cómo corre prod. El código, la migración y los tests no esperan a D1.
- Efecto lateral: `google_auto_create` depende de `ENVIRONMENT != "prod"`; sin `ENVIRONMENT=dev` el desarrollo local deja de autocrear cuentas Google (por eso T1).
- Comparte `ci.yml` con US-SEC-03 y US-SEC-11, y `main.py` con US-SEC-06 y US-SEC-10.

## Preguntas abiertas

- P2 (D2): ¿confirmás `ENVIRONMENT` con default `prod` (en vez de variable obligatoria sin default)?
- P9: ¿se mergea PR #110 antes que esta US?
- P1 (D1): con qué rol conecta hoy producción a Postgres (para el runbook).

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño y el doble check. El rechazo de `FORWARDED_ALLOW_IPS=*` queda solo en esta US (no en US-SEC-04), como sugiere el doble check.
- L2 (2026-12-12): implementada sobre la rama de PR #110 (`feat/db-statement-timeout`, sin mergear todavía); el PR de esta US lo incluye hasta que #110 entre a `main`. T1-T8 con TDD (rojo observado en cada test nuevo). Decisión P2 (default `prod`) tomada con la recomendación del diseño, a confirmar por Gaspar. `DATABASE_URL` vive en `Settings` como valor crudo; fuera de `prod` `settings.database_url` cae a la base local, y en `prod` vacío corta el arranque. `FORWARDED_ALLOW_IPS` se lee en `Settings` solo para validarlo (uvicorn lo sigue leyendo del entorno). El lifespan en `prod` llama `assert_restricted_role(engine)` y no corre `init_db`. Migración `0027_restrict_app_role.sql`. T9 (runbook de producción, `security.md` §3 y §4) no hecha: espera D1. `backend/.env.example` ya tiene `ENVIRONMENT=dev` (T1).
- L3 (2026-12-19): revisión de code-reviewer (pedido de Gaspar "Pasale #118 al dev") con 3 bloqueantes, corregidos con TDD:
  1. Base de prod nueva sin tablas (en prod ya no corre `init_db`): `scripts/init_schema.py` arma el esquema una vez, conectado como dueño de la base (idempotente). En prod el `lifespan` llama `assert_schema_ready(Base, engine)` y corta el arranque nombrando el comando si faltan tablas. Orden en una base nueva: `init_schema.py` → 0018, 0026, 0027 como superuser → runbook (password de `toscana_app`, T9).
  2. Correr 0027 dos veces borraba la password que puso el runbook: ahora la borra una sola vez y deja una marca en el comentario del rol; las corridas siguientes no la tocan.
  3. Con `ENVIRONMENT` en `prod` por defecto el backend local no arrancaba: `backend/dev.sh` pone `ENVIRONMENT=dev` si falta, `AGENTS.md` usa `./dev.sh`, y si la configuración de prod falla sin `ENVIRONMENT` definido el error explica cómo correr local. P2 (default `prod`) sigue a confirmar por Gaspar: la alternativa es default `dev`.
