# US-SEC-03 — Postgres sin exposición

Estado: **BLOQUEADA por D1** (cómo corre producción). Las tareas son provisorias y se re-planifican cuando D1 se cierre.

Objetivo: que Postgres no quede publicado en todas las interfaces con el superuser y una password conocida.
Branch: sugerida `fix/us-sec-03-postgres-sin-exposicion`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, CI.
Capas: infra + docs. Esfuerzo: S.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que la base de datos solo sea alcanzable desde la propia máquina o la red interna
PARA que nadie en la red pueda entrar a Postgres con el superuser.

## Fuente de verdad

- Diseño: G3 y US-SEC-03 (hallazgo #3). Decisión D1. ADR propuesto 0005 (topología de producción).
- Doble check: "Bloqueada (D1)". El diseño deja `127.0.0.1:5432` y un check de "solo loopback", y eso contradice `security.md` §3 ("sin puerto publicado" y check de CI que falla si `db` tiene `ports`).
- `PREGUNTAS.md` "AFRelay D4" (2026-12-04): el backend corre en el host del mini-PC y llama a AFRelay por loopback. Si prod es así, un Postgres en red `internal: true` sin `ports` queda inalcanzable para el backend.
- Código verificado en `main`: `docker-compose.yml` publica `db` en `"5432:5432"` con `POSTGRES_USER: postgres` y `POSTGRES_PASSWORD: password`; `afrelay` ya usa `127.0.0.1:8110:8000`, `${VAR:?...}` y la red `toscana`. No hay compose de producción en el repo.

## Specs (provisorias)

- S1. En `docker-compose.yml`, `db` publica solo en `127.0.0.1:5432`, toma `${POSTGRES_PASSWORD:?...}` y se une a la red `toscana`.
- S2. Producción: compose propio o documentación del deploy real, según D1.
- S3. Check de CI sobre el compose, con la regla que fije el ADR 0005 o el §3 actualizado.
- S4. En el mismo PR: actualizar `security.md` §3 (loopback permitido, nunca `0.0.0.0`) o registrar el ADR 0005. Si no, el estándar y el check de CI quedan en conflicto.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | docs | Registrar la decisión de topología (ADR 0005) o actualizar §3 | `docs/adr/0005-*.md` o `docs/specs/security.md` §3 | P1 | Estándar y diseño dicen lo mismo | blocked |
| T2 | infra | `db` en `127.0.0.1:5432`, `POSTGRES_PASSWORD` obligatorio, red `toscana` (S1) | `docker-compose.yml`, el `.env.example` que lea el compose | T1 | `docker compose config` falla sin `POSTGRES_PASSWORD`; `uv run pytest -q` y el e2e siguen andando contra `localhost:5432` | done |
| T3 | infra (CI) | Check de CI sobre el compose (S3) | `.github/workflows/ci.yml` | T1, T2 | El check falla si `db` publica en algo distinto de lo permitido | done |
| T4 | docs | Nota para volúmenes de desarrollo ya inicializados (cambiar la variable no rota la password: `ALTER USER postgres PASSWORD` o recrear el volumen) | `README.md` o `security.md` | T2 | La nota existe y nombra los dos caminos | done |
| T5 | infra/docs | Producción según D1 (S2) | a definir con D1 | P1 | Producción documentada sin Postgres expuesto | blocked |

## DoD

- [ ] D1 cerrada y ADR 0005 o §3 actualizado.
- [ ] Suite backend y e2e verdes con el compose nuevo.
- [ ] Check de CI rojo ante un `ports` no permitido (probado en el PR).
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por D1**.
- Comparte `ci.yml` con US-SEC-02 y US-SEC-11.
- Hoy solo existe `backend/.env.example`; el compose lee el `.env` de la raíz. Definir con D1 dónde van las variables nuevas.

## Preguntas abiertas

- P1 (D1): ¿qué proxy hay y en qué host o red, producción usa este `docker-compose.yml`, con qué rol conecta la app y dónde corre pdfgenerator?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master. US marcada bloqueada por D1 según el doble check.
- L2 (2026-12-12): por pedido de Gaspar (vía scrum-master) se adelantan T2-T4 sin esperar D1. T2: `db` en `127.0.0.1:5432`, `POSTGRES_PASSWORD` con `${...:?}` y red `toscana`; `.env.example` nuevo en la raíz (el que lee el compose). T3: job `compose` en CI con `.github/scripts/check_compose_db_ports.py` (lee `docker compose config --format json`; falla si `db` publica fuera de 127.0.0.1/::1 o usa `network_mode: host`) y sus tests; contra el compose de `main` el check falla. T4: sección "Base de datos local" en el README con los dos caminos. T1 (ADR 0005 o §3) y T5 siguen bloqueadas por D1: hasta T1, `security.md` §3 ("sin puerto publicado") y el check de CI (loopback permitido) dicen cosas distintas.
