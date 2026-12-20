# US-SEC-12 — CORS cerrado

Objetivo: que la API solo acepte pedidos con credenciales desde los orígenes de Toscana, con métodos y headers explícitos, y que no arranque en producción con un `*` o un origen inseguro en la lista.
Branch: sugerida `fix/us-sec-12-cors-cerrado`, **sobre `main` con PR #118 mergeado** (toca `core/config.py` y `main.py`). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: backend + docs. Un solo PR. Esfuerzo: S. Riesgo: alto.
Medida de Gaspar: 3 "Cerrá CORS sin asterisco".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que solo mi web pueda llamar a la API con la sesión del usuario
PARA que otro sitio no pueda usar la sesión de un cliente o del admin.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 3.
- `docs/specs/security.md` §19 (solo TLS en producción). CORS no tiene ítem propio en §1-§20.
- Código verificado en `main` (`c6f2c36`):
  - `backend/src/main.py`: `CORSMiddleware(allow_origins=app_settings.CORS_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])`.
  - `backend/src/core/config.py`: `CORS_ORIGINS` sale de la variable `CORS_ORIGINS` (default `http://localhost:3000`) sin validar; `validate_for_startup()` no la revisa.
  - `backend/src/api/v1/auth/google.py`: el chequeo anti-CSRF del login usa `CORS_ORIGINS` cuando falta `Sec-Fetch-Site`. Un `*` en la lista no matchea ningún `Origin`, pero tampoco hay test que lo cubra.
- PRs abiertos que tocan los mismos archivos: #118 (US-SEC-02, `config.py` y `main.py`), #126 (US-SAB-01, `config.py` y `main.py`), #110/#119/#120/#121/#123 (`main.py`).

## Specs

- S1. En `prod`, `validate_for_startup()` corta el arranque si `CORS_ORIGINS` está vacía, contiene `*`, o tiene un origen que no es `https://host[:puerto]` exacto (sin path, sin barra final).
- S2. En `dev` se aceptan orígenes `http://localhost:*` y `http://127.0.0.1:*`, pero nunca `*`.
- S3. `allow_methods` y `allow_headers` pasan a listas explícitas, como constantes con nombre. La lista sale de lo que hoy usa el front (métodos de los services y headers que manda `src/lib/api.ts`); la fija la arquitectura.
- S4. Un preflight desde un origen que no está en la lista no recibe `Access-Control-Allow-Origin` ni `Access-Control-Allow-Credentials`. Desde un origen permitido sí, con el origen exacto (nunca `*`).
- S5. Docs: subsección CORS en `security.md` (regla y dónde se valida) y `backend/.env.example` con el formato de `CORS_ORIGINS`.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Validación de `CORS_ORIGINS` en el arranque (S1, S2) | `backend/src/core/config.py`, `backend/tests/unit/test_startup_config.py` | #118 | Tests rojos primero: `prod` con `*`, vacía, `http://`, con path → `RuntimeError`; `prod` con `https://toscana.app` → arranca; `dev` con `*` → `RuntimeError` | pending |
| T2 | backend | Métodos y headers explícitos (S3) | `backend/src/main.py` | T1 | Constantes con nombre; ningún `"*"` en la config de CORS | pending |
| T3 | backend | Tests de preflight (S4) | `backend/tests/integration/api/test_cors.py` (nuevo) | T2 | Origen ajeno: sin `Access-Control-Allow-Origin`; origen permitido: origen exacto + credenciales; método fuera de la lista: rechazado | pending |
| T4 | backend | Test del anti-CSRF del login con la lista validada | `backend/tests/integration/api/test_google_auth_api.py` | T1 | `Origin` ajeno sin `Sec-Fetch-Site` → 403 | pending |
| T5 | docs | `security.md` y `.env.example` (S5) | `docs/specs/security.md`, `backend/.env.example` | T1-T3 | La regla escrita coincide con el código | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `uv run pytest -q` y `python backend/e2e/run.py` verdes.
- [ ] Ningún `"*"` en la config de CORS.
- [ ] Login con Google y llamadas del front siguen funcionando desde el origen permitido (e2e).
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #118 (mismas líneas de `config.py` y `main.py`). Si #126 entra antes, rebase sobre él.
- Antes de desplegar: confirmar el valor real de `CORS_ORIGINS` en producción (D1).

## Preguntas abiertas

- Ninguna propia. El valor de producción sale de D1.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 3 de Gaspar.
