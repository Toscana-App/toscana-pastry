# Refresh token reuse grace window — ventana de gracia de 30 s en la rotación

Objetivo: que un reintento del refresh con el token anterior, dentro de una ventana de gracia corta, no desloguee al usuario, sin debilitar la detección de robo fuera de la ventana. Backend únicamente, sin dependencias nuevas.
Baseline: `origin/main` @ `5b8b147c` (2026-12-28). Acota la S4 de `odd/tasks/jwt-refresh-rotation.md` (DONE): la revocación de familia ante reuso queda reservada a reuso fuera de ventana y token desconocido. No absorbe nada de US-SEC-16 (vida de cookie/logout, T2 bloqueado).
Branch: `feature/refresh-reuse-grace` sobre `origin/main`. Delivery: 1 PR (T1–T3), draft desde el primer commit.

## Estado actual (evidencia en origin/main)

- `backend/src/domain/auth/sessions.py:42-54` `rotate_session`: si `repo.consume(jti)` devuelve falso, llama `repo.revoke_family(fam)` y levanta `InvalidRefreshToken`, sin distinguir el motivo del fallo. La decodificación fallida (l. 44-47) ya responde 401 sin revocar.
- `backend/src/data/repositories/sql_refresh_token_repository.py:24-36` `consume`: `UPDATE ... WHERE jti=? AND revoked_at IS NULL AND expires_at > now` y devuelve solo un booleano; consumido, vencido y desconocido son indistinguibles para el dominio. El `now` se calcula dentro del repo, sin inyección.
- Puerto: `RefreshTokenRepository` en `backend/src/domain/repositories.py:53-72` (`add`, `consume -> bool`, `revoke_family`, `revoke_all_for_user`). `_issue` (`sessions.py:21-34`) hace `add` y emite el JWT; el JWT de refresh es determinista desde `jti`/`family_id`/`user_id`, no se guarda el token en claro.
- Tabla `refresh_tokens` (migración `0010_refresh_tokens.sql`): `jti` PK, `user_id`, `family_id`, `expires_at`, `revoked_at`, `created_at`. No guarda el vínculo token consumido → sucesor.
- Test que fija el comportamiento actual: `backend/tests/integration/api/test_auth_api.py:146-166` `test_reusing_rotated_refresh_token_revokes_the_family` reutiliza de inmediato (dentro de la ventana) y exige 401 + familia revocada. No existe test de reuso dentro de ventana ni de token vencido con sucesor vigente.
- `POST /api/v1/auth/refresh` (`backend/src/api/v1/auth/router.py:360-369`) no recibe `now`; responde 204 con las dos cookies. Frontend deduplica solo en vuelo y por pestaña (`refreshInFlight` en `frontend/src/lib/api.ts`): no cubre pérdida de respuesta ni otros clientes.
- Migraciones en `main` hasta `0034` (payment-expiry-sweep). `0035` es la siguiente libre; verificar PRs abiertos al implementar.

## Specs

- **S1. Ventana de gracia.** Reuso de un token ya consumido dentro de 30 s de su consumo (`now - revoked_at <= 30 s`) se trata como reintento del mismo refresh: responde 204 con el **sucesor ya emitido** (reemitido desde el registro almacenado) y la sesión sigue viva. Nunca se emite un token nuevo en este camino, salvo completar una rotación interrumpida sin sucesor registrado (D3).
- **S2. Fuera de ventana / desconocido.** Reuso fuera de la ventana, o token con firma válida pero sin registro (`jti` desconocido) contra familia activa: 401 y revocación de familia, como hoy.
- **S3. Token vencido.** Token vencido presentado contra familia con sucesor vigente: 401 y se rechaza ese token, **sin revocar la familia**. El vencimiento no prueba robo; revocar mataría la sesión legítima del sucesor.
- **S4. Rotación atómica.** Una rotación consume el token, emite el sucesor y registra el vínculo consumido → sucesor en una sola transacción. Si la emisión del sucesor falla, el consumo se revierte.
- **S5. DDD.** El repositorio expone solo primitivas que distinguen el motivo (intento de consumo, lectura de estado del registro, registro del vínculo, revocación), con `now` inyectado en el puerto. La decisión (dentro/fuera de ventana, vencido, desconocido) vive en el dominio (`rotate_session`). Cero lógica de negocio en SQL/transacciones.
- **S6. Sin cambios de contrato.** Cookies, TTLs, logout y `get_current_user` no cambian. Éxito sigue 204 con las dos cookies; fallo sigue 401.

## Decisiones

- **D1. Ventana de gracia: 30 s**, configurable en `settings` (`REFRESH_REUSE_GRACE_SECONDS`, sin magic numbers, como S6 de la rotación). Aprobada por Gaspar, 2026-12-28. Cubre reintento por pérdida de respuesta/timeout; dentro de la ventana solo se devuelve el sucesor ya emitido.
- **D2. Vencido con sucesor vigente: no revoca** (401 solo). Aprobada por Gaspar, 2026-12-28. Revocación reservada a reuso fuera de ventana y token desconocido contra familia activa.
- **D3. Sucesor sin registrar.** Si el token fue consumido dentro de ventana pero no hay sucesor registrado (rotación interrumpida entre consumo y emisión), se completa la rotación una sola vez (emite el sucesor en la misma familia y registra el vínculo). No se revoca: es el mismo reintento.
- **D4. Migración `0035_refresh_token_successor.sql`**: columna `successor_jti VARCHAR NULL` (con FK opcional a `refresh_tokens(jti)` — evaluar si la FK rompe el borrado en cascada; si duda, columna sin FK + índice) sobre `refresh_tokens`. Inmutable, numerada, portable: el `upgrade` corre en SQLite y Postgres. Número a re-verificar contra `main` y PRs abiertos al implementar.
- **D5. `now` inyectado.** `rotate_session(repo, token, now=None)` y las primitivas del puerto reciben `now` explícito (default: hora actual UTC). Habilita testear el borde de la ventana sin dormir el test. El router no necesita cambiar.

## Tasks

| ID | Qué | Archivos | Depende de | Criterio de aceptación | Status |
|----|-----|----------|------------|------------------------|--------|
| T0 | Docs: este ODD | `odd/tasks/refresh-reuse-grace.md` | — | Archivo creado contra baseline `5b8b147c`; board en `proposed` (ver Log L2: pendiente por `kanvas.json` sucio y CLI ausente) | Status: DONE [creado 2026-12-28] |
| T1 | Migración + puerto y primitivas | `backend/migrations/0035_refresh_token_successor.sql` (nuevo), `backend/src/data/models.py` (`RefreshTokenORM.successor_jti`), `backend/src/domain/repositories.py` (puerto: estado del registro, intento de consumo, vínculo), `backend/src/data/repositories/sql_refresh_token_repository.py`, test de migración | — | Migración corre en SQLite y Postgres; primitivas distinguen consumido/vencido/desconocido y devuelven `revoked_at`/`expires_at`/sucesor; sin lógica de negocio en SQL | Status: DONE [f9ee2846, PR #221] |
| T2 | Dominio: ventana y criterio del vencido | `backend/src/domain/auth/sessions.py` (`rotate_session` con `now`, decide por motivo; S1–S4), `backend/src/core/config.py` (`REFRESH_REUSE_GRACE_SECONDS=30`), tests unit de dominio | T1 | Dentro de ventana → sucesor ya emitido, sin revocar; fuera de ventana → revocar; vencido con sucesor → 401 sin revocar; desconocido → revocar; rotación consume+emite+vínculo en una transacción | Status: DONE [83a93b45 + c59eea11 (sucesor vivo), PR #221] |
| T3 | Integración y gate | `backend/tests/integration/api/test_auth_api.py` (reescribir `test_reusing_rotated_refresh_token_revokes_the_family` al caso fuera de ventana con `now` inyectado; sumar dentro de ventana y vencido con sucesor), `docs/specs/security.md` §9 (acotar la regla de reuso) | T2 | Los tres casos de aceptación verdes con 204/401 y cookies; suite backend + e2e verdes | Status: DONE [5bf38ba6, PR #221] |

## Status

- Baseline de verificación: `origin/main` @ `5b8b147c` (2026-12-28).
- Orden de delivery: T0 → T1 → T2 → T3, un solo PR `feature/refresh-reuse-grace`, draft desde el primer commit.
- Pendiente explícito: registro en Kanvas (grupo GS, `proposed`). Bloqueado: `kanvas.json` con cambios sin commitear de otro frente (51 inserciones, AF-02/GS-05/GS-06; no pisar) y CLI `.agents/skills/kanvas/kanvas.py` ausente en el checkout. Registrar apenas el board esté limpio, con `--as scrum-master`.

## Log

- L1 (2026-12-28): propuesta de product-analyst auditada contra `origin/main` @ `5b8b147c`. Confirmado: `consume` binario, sin vínculo token→sucesor, test de reuso inmediato que fija revocación. Tensiones: S4 de jwt-refresh-rotation (acotada por D1/D2) y test de reuso inmediato (reescritura en T3).
- L2 (2026-12-28): OK de Gaspar a ventana 30 s configurable y vencido sin revocación. ODD creado. Kanvas no registrado: `kanvas.json` modificado sin commitear y CLI ausente; pendiente explícito, sin pisar ese trabajo.

- L3 (2026-12-28): T1–T3 implementados en PR #221 (draft): migración 0035 + primitivas, rotate_session con ventana 30 s y verificación de sucesor vivo, integración fuera/dentro de ventana y vencido, security.md §9. Gate: suite 3426 passed (2 fallos TZ preexistentes en order-window), e2e 52/52. Revisión final: Approve with comments.
- L4 (2026-12-28): Medium de revisión final — rotación no atómica (consume/add/record_successor commiteaban por separado). Corregido con primitivo `rotate` de una sola transacción (consume guardado + insert + vínculo, un commit, rollback si el guard falla); dominio ya no usa consume/add/record_successor en el camino feliz. Revisión de nuevo pendiente.
