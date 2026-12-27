# US-SEC-13 — Errores sin info interna y sin restos de debug

Objetivo: que ninguna respuesta de error muestre trazas, textos de excepciones de librerías ni pistas de por qué falló la autenticación, y que no queden restos de debug en el repo.
Branch: sugerida `fix/us-sec-13-errores-sin-info-interna`, **sobre `main` con #118, #119 y #120 mergeados** (todos tocan `main.py`). Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend y `pdfgenerator/`), `python backend/e2e/run.py`.
Capas: backend + pdfgenerator + docs. Un solo PR. Esfuerzo: S. Riesgo: medio.
Medidas de Gaspar: 16 "Errores sin info interna" y la parte de debug de la 20 "Sacá admin y debug".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que los errores digan solo lo que el usuario necesita saber
PARA que un atacante no aprenda cómo está hecha la app mirando las respuestas.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medidas 16 y 20.
- `docs/specs/security.md` §6 ("Respuesta 401 genérica, sin revelar por qué falló").
- Decisiones ya tomadas: errores con `HTTPException` y `detail` en español (#108); 422 para validación (#109).
- Código verificado en `main` (`c6f2c36`):
  - `backend/src/api/v1/auth/google.py`: `_unauthorized_google(f"Invalid Google token: {exc}")` devuelve el texto de la excepción de `google-auth` al cliente.
  - `backend/src/api/v1/dependencies.py` (`get_current_user`): 401 con cuatro textos distintos ("Invalid or missing token", "Invalid token payload", "Could not validate credentials", "User not found").
  - `backend/src/main.py`: no hay handler para `Exception`; un error no controlado responde el texto plano por defecto de Starlette, sin formato JSON.
  - `test_product_editor_fix.js` en la raíz: script que solo imprime mensajes (resto de debug).
  - `/docs`, `/redoc`, `/openapi.json` y el `echo` SQL en prod ya los cubre US-SEC-02 (PR #118).
- Fuera de alcance: pasar a español los ~40 `detail` en inglés con código de máquina (pregunta abierta en el PR #124 de reglas).

## Specs

- S1. Handler para `Exception` en la API: 500 con `{"detail": "<texto genérico en español>"}`, sin tipo, mensaje ni traza; la traza va al log del servidor con un identificador de error. Si el identificador también va en el body lo decide la arquitectura.
- S2. `get_current_user`: el mismo `detail` en todos los 401 (§6). El motivo solo en el log, sin el token.
- S3. `google_signin`: el 401 por token inválido no incluye el texto de la excepción; el motivo queda en el `logger.warning` que ya existe.
- S4. pdfgenerator: el mismo criterio para sus errores no controlados.
- S5. Se borra `test_product_editor_fix.js` si nada lo usa (CI, scripts, docs).
- S6. Docs: `security.md` §6 (401 genérica, ya escrita) y una línea nueva sobre el 500 genérico.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Handler genérico de 500 (S1) | `backend/src/main.py`, `backend/tests/integration/api/test_unhandled_errors.py` (nuevo) | #118, #119, #120 | Test con una ruta de prueba que lanza `RuntimeError("secreto interno")`: 500 JSON, el body no contiene "secreto interno", "RuntimeError" ni "Traceback"; el log sí | pending |
| T2 | backend | 401 único (S2) | `backend/src/api/v1/dependencies.py`, tests de auth | — | Sin token, token roto, `sub` faltante y usuario borrado → mismo status y mismo `detail` | pending |
| T3 | backend | Login con Google sin texto de excepción (S3) | `backend/src/api/v1/auth/google.py`, `backend/tests/integration/api/test_google_auth_api.py` | — | Token inválido → 401 cuyo `detail` no contiene el mensaje de la excepción | pending |
| T4 | pdfgenerator | Handler genérico (S4) | `pdfgenerator/src/pdfgenerator/server.py`, `pdfgenerator/tests/` | #120 | Mismo criterio que T1 | pending |
| T5 | repo | Borrar el script de debug (S5) | `test_product_editor_fix.js` | — | Ningún archivo lo referencia; CI verde | pending |
| T6 | docs | `security.md` (S6) | `docs/specs/security.md` | T1-T4 | Texto alineado con el código | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `uv run pytest -q` (backend y pdfgenerator) y e2e verdes.
- [ ] Ninguna respuesta de error incluye texto de excepción, nombre de clase ni traza.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #118, #119 y #120 (handlers en `main.py`, `server.py` del pdfgenerator).

## Preguntas abiertas

- Ninguna propia.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde las medidas 16 y 20 de Gaspar.
