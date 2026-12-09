# Brief A3 — infra: AFRelay en docker-compose (T2)

Tarea: T2 de `odd/tasks/afrelay-migration.md`. Infra only: AFRelay corre como
servicio fijo + patcheado, con volúmenes de certs/TA, y la compose raíz trae
`db` + `afrelay`. **Cero código de backend en este task.**

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Specs S3/S5 + Investigación §2 (auth),
  §3 (ciclo de TA, volúmenes, URLs homo/prod), §7 riesgos 4-5.
- AFRelay @ `f9869d8f7c5f61534f29ae8c63ddfc8a635eefd3` (upstream, solo
  referencia de build — **no se modifica el repo upstream**, el patch vive en
  `infra/afrelay/`).
- `PREGUNTAS.md` (2026-12-04): D1 (patch checked-in, sin fork) y D4 (compose
  única en la raíz) — si están ABIERTAS y sin default aprobado, **no
  arrancar** (el orquestador lo resuelve antes).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- **No commitear ni pushar** — el orquestador lo hace.
- Docker disponible en el host? Verificar primero (`docker version`). Si no:
  DoD parcial (build no ejecutable) y declararlo en el output.

## TDD: RED primero
El "rojo" son los checks de infra, ejecutados en este orden antes de dar la
tarea por buena:
1. `cd infra/afrelay && git apply --check 0001-env-flag.patch` contra un clone
   de AFRelay @ f9869d8 (simular el build) → OK.
2. `docker compose build afrelay` → la etapa del patch pasa (si falla el
   build, el patch no aplica: es el bug a perseguir).
3. `docker compose up -d db afrelay` → `docker compose ps` → afrelay
   **healthy** (HEALTHCHECK `/health/liveness`).
4. `curl -fsS http://127.0.0.1:8110/wsfev1/health/readiness` → 200 (con
   `AFRELAY_ENV=homo` y sin certs cargados la readiness puede fallar en el
   paso WSFE — el liveness sí debe ser 200; documentar cuál de los dos
   depende del certificado).
5. `docker compose run --rm --env AFRELAY_ENV=prod afrelay` (o exec) → el
   service resuelve URLs de producción (verificar leyendo
   `url_manager.get_wsfe_url()`/`get_wsaa_url()` vía python -c dentro del
   container) sin tocar el código.
6. `curl` sin header `Authorization` a `POST /wsfev1/FECompUltimoAutorizado`
   → **401** (el bearer está activo).
7. `.env` ausente con `AFRELAY_JWT_SECRET` vacío → `docker compose up`
   **falla** (interpolación `${AFRELAY_JWT_SECRET:?...}`) — el default
   `default-secret-change-me` no puede llegar a prod.

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `infra/afrelay/Dockerfile` | NUEVO: multi-stage `python:3.11-slim`; build-arg `AFRELAY_REF` (default `f9869d8f7c5f61534f29ae8c63ddfc8a635eefd3`); `git clone` + `git checkout ${AFRELAY_REF}` de AFRelay; `git apply --check` + `git apply` de `0001-env-flag.patch` (copia previa); `pip install -r requirements.txt` (pins upstream: fastapi 0.115.12, uvicorn 0.40.0, gunicorn 24.1.1, httpx 0.25.2, lxml 5.4.0, xmltodict 1.0.4, cryptography 46.0.3, apscheduler 3.11.2, ntplib 0.4.0, tenacity 9.1.2, python-dotenv 1.2.1, jinja2 3.1.6); `COPY --from=builder` de `/app`; `USER appuser` (uid 1000); `EXPOSE 8000`; `HEALTHCHECK` curl/`/health/liveness`; `CMD gunicorn -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 "src.shared.main:app"` (verificar el entrypoint real de `src/shared/main.py` en el clone antes de fijar el module path) |
| `infra/afrelay/0001-env-flag.patch` | NUEVO: patch git (diff) contra `f9869d8` que modifica **solo** `src/wsfev1/soap_client/url_manager.py` y `src/wsaa/soap_client/url_manager.py`: `IS_WSFE_PRODUCTION`/`IS_WSAA_PRODUCTION` → `os.environ.get("AFRELAY_ENV", "homo") == "prod"` (import `os`). Con cabecera de asunto (estilo git format-patch, asunto en inglés). **Debe aplicar limpio con `git apply --check` en f9869d8** |
| `infra/afrelay/README.md` | NUEVO: qué es AFRelay y por qué corre aparte; carga de certificados (`returned_certificate.pem` + `PrivateKey.key` de ARCA, CUIT correspondiente) en `infra/afrelay/certs/`; `infra/afrelay/xml/` para el TA (no commitear contenido); `AFRELAY_ENV` (homo/prod) y qué URLs implica cada una; `AFRELAY_JWT_SECRET` (obligatorio, sin default); `DOCS_USERNAME`/`DOCS_PASSWORD` para `/docs`; cómo leer el healthcheck; ciclo de TA (scheduler 11h, NTP) — resumen de la Investigación §3 del task file |
| `infra/afrelay/certs/.gitkeep` | NUEVO (directorio del volumen de certs) |
| `infra/afrelay/xml/.gitkeep` | NUEVO (directorio del volumen del TA) |
| `docker-compose.yml` | NUEVO (no existe en el repo): servicio `db` (Postgres — extraer la config actual de cómo corre hoy: si hoy no hay compose, documentar la config mínima equivalente: imagen, volumen de datos, `POSTGRES_DB/USER/PASSWORD` vía env con `?` default explícito, healthcheck pg_isready) y `afrelay` (build `./infra/afrelay`, image `toscana/afrelay:f9869d8`, env `AFRELAY_ENV=${AFRELAY_ENV:-homo}`, `AFRELAY_JWT_SECRET=${AFRELAY_JWT_SECRET:?…}`, `DOCS_USERNAME=${DOCS_USERNAME:-…}`, `DOCS_PASSWORD=${DOCS_PASSWORD:?…}`, ports `"127.0.0.1:8110:8000"` (sin binding público), volumes `./infra/afrelay/certs:/app/src/shared/app_certs:ro` + `./infra/afrelay/xml:/app/src/shared/app_xml_files`, depends_on `db` solo si AFRelay lo requiere (verificar — hoy no: **no** agregar depends_on sin necesidad), red `toscana` (created)) |
| `.gitignore` | APPEND: `infra/afrelay/certs/*` y `infra/afrelay/xml/*` (excluyendo los `.gitkeep`) — patrón `infra/afrelay/certs/*` + `!infra/afrelay/certs/.gitkeep` |
| `.env.example` (raíz, si no existe; si existe: APPEND) | NUEVO/APPEND: `AFRELAY_ENV=homo`, `AFRELAY_JWT_SECRET=` (vacío, con comentario: obligatorio, sin default), `DOCS_USERNAME=`, `DOCS_PASSWORD=` |

## Reglas (testeables)
1. **Imutabilidad del upstream**: el Dockerfile no modifica AFRelay salvo
   aplicando `0001-env-flag.patch`; el tag de imagen lleva el commit
   (`toscana/afrelay:f9869d8`).
2. **El patch toca 2 archivos** (los dos `url_manager.py`) y nada más; no
   cambia URLs, no cambia el scheduler, no agrega dependencias.
3. **Sin exposición pública**: el único port publicado de afrelay es
   `127.0.0.1:8110`; la compose no publica 8000 a 0.0.0.0.
4. **Secretos obligatorios**: `AFRELAY_JWT_SECRET` y `DOCS_PASSWORD` con `:?`
   (el `up` falla sin ellos); `DOCS_USERNAME` puede tener default no vacío
   (documentado).
5. **Volúmenes**: certs en `:ro`; xml writable (el TA se escribe).
6. `.gitignore` cubre contenido de certs/xml; los `.gitkeep` quedan trackeados.
7. Ningún archivo del repo trae credenciales ARCA (grep de `BEGIN`
   PRIVATE/certificate en `infra/` → solo el README como texto de ejemplo).

## Prohibiciones (safe mode)
1. No tocar `backend/` (ningún archivo), ni `frontend/`, ni `pdfgenerator/`.
2. No modificar el repo upstream de AFRelay ni clonarlo dentro del repo
   (el fetch vive en el Dockerfile).
3. No agregar servicios nuevos a la compose (solo `db` + `afrelay` + red).
4. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay
git status --short
docker compose config -q            # sintaxis de la compose
docker compose build afrelay        # (si hay Docker)
docker compose up -d db afrelay && sleep 5 && docker compose ps   # (si hay Docker)
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8110/health/liveness
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8110/wsfev1/FECompUltimoAutorizado -H 'Content-Type: application/json' -d '{}'
```
→ status = solo los archivos del alcance; liveness 200; POST sin bearer → 401.
Sin Docker: declarar DoD parcial y listar qué checks quedaron para el CI/host.

## Output esperado
1. Archivos tocados.
2. Resultado literal de cada check del gate (o motivo de DoD parcial).
3. Confirmación: el patch aplica con `git apply --check` en f9869d8 y toca
   exactamente 2 archivos.
4. Dudas/bloqueantes.
