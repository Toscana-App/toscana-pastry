# Entorno local

## Requisitos

Docker, Python 3.12 con `uv`, y Node 22. `arca-processor/` usa Bun y solo hace falta para documentos ARCA.

## Primera vez

1. Copiar `.env.example` a `.env` en la raíz y completar `POSTGRES_PASSWORD` y `ARCA_SERVICE_TOKEN`. El compose no
   arranca sin las dos, aunque solo levantes la base. Detalle en el [README](../../README.md).
2. Copiar `frontend/.env.example` a `frontend/.env.local`.
3. `docker compose up -d db`
4. En `backend/`: `uv sync --frozen` y `./dev.sh`
5. En `frontend/`: `npm ci` y `npm run dev`
6. Una vez por clon: `git config core.hooksPath .githooks`

Los comandos de tests y gates están en [`AGENTS.md`](../../AGENTS.md#commands).

## Puertos

| Servicio | Puerto | Cuándo hace falta |
|---|---|---|
| Frontend | 3000 (fijo, `strictPort`) | Siempre |
| API | 8000 | Siempre |
| Postgres | 5432, solo loopback | Siempre |
| `pdfgenerator` | 8100 | PDF de presupuestos, listas, exportaciones y facturas |
| `arca-service` | 8120 | Emitir facturas |
| `arca-processor` | 8200 | Documentos ARCA |

La suite `backend/e2e/` también usa el 8100: no se puede correr con `pdfgenerator` levantado en ese puerto.

## Variables de entorno

| Dónde se define | Quién la lee | Regla |
|---|---|---|
| `.env` de la raíz | `docker-compose.yml` y `backend/dev.sh` | Nunca se commitea |
| `backend/.env.example` | Nadie: es la referencia de variables de la API | `dev.sh` carga solo el `.env` de la raíz |
| `frontend/.env.local` | Vite, al compilar | Todo `VITE_*` es público |
| `arca-processor/.env` | Su compose propio | Mismo `ARCA_API_TOKEN` que el backend |

- La lista completa del backend y sus validaciones viven en `backend/src/core/config.py`. Una variable nueva se agrega
  a `Settings`, se valida en `validate_for_startup()` y se documenta en el `.env.example`.
- Sin `ENVIRONMENT=dev` la API arranca como producción y rechaza los secretos de desarrollo. `dev.sh` ya lo define.
- Una `VITE_*` nueva entra en la lista permitida de `frontend/src/public-env.test.ts`, y solo si es pública.

## Worktrees y agentes en paralelo

- Los worktrees van en `.worktrees/<nombre>`, creados desde un `origin/main` recién bajado.
- **La base de tests y los puertos no se separan por worktree.** La suite vacía las tablas antes de cada test: dos
  agentes contra la misma base se pisan. Usar un `TEST_DATABASE_URL` propio, con nombre terminado en `_test`.
- La suite e2e borra y recrea `toscana_e2e_db`: una sola corrida a la vez por máquina.
- El pre-commit usa el Ruff del worktree o, si no hay, el del checkout principal.
