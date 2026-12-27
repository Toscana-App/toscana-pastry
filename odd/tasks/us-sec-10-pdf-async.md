# US-SEC-10 — Servicio de PDF async y acotado

Objetivo: que un render de PDF lento o una respuesta gigante del pdfgenerator no frene la API, y que el pdfgenerator tenga límites propios.
Branch: sugerida `fix/us-sec-10-pdf-async`, sobre `main` con US-SEC-06 mergeada. Delivery: ask-on-risk. Runners: `uv run pytest -q` (backend y `pdfgenerator/`).
Capas: backend (domain + data + api) y pdfgenerator. Esfuerzo: M.

## Historia

COMO usuario de la web de Toscana
QUIERO que generar un PDF no deje la web colgada para los demás
PARA seguir usando el sistema aunque el servicio de PDF ande lento.

## Fuente de verdad

- Diseño: G10 y US-SEC-10 (A2, #25, #30).
- Doble check: "Cumple" (corrige Async-first de `AGENTS.md`); sugiere un solo `httpx.AsyncClient` creado en el `lifespan` o como dependencia, tope de respuesta como constante y mantener el handler 503 `problem+json` de `PdfServiceError`.
- Código verificado en `main`:
  - `backend/src/data/pdf/client.py:41-56`: `PdfClient` con `httpx.post` síncrono, timeout 30 s, sin tope de respuesta.
  - `backend/src/domain/pdf.py`: puertos `PdfRenderer`/`InvoicePdfRenderer` síncronos.
  - **`backend/src/api/v1/pdf/router.py` ya llama `await asyncio.to_thread(renderer.render, ...)`**: ahí el render no bloquea el event loop. A2 ("congela toda la API") hay que confirmarlo en los otros llamadores (presupuestos, órdenes, productos, invoicing).
  - `backend/src/main.py`: handler 503 `problem+json` de `PdfServiceError`.
  - `pdfgenerator/src/pdfgenerator/server.py:131`: bind por `PDFGEN_HOST`, default `127.0.0.1`; sin `limit_concurrency`.

## Specs

- S1. Puertos `PdfRenderer`/`InvoicePdfRenderer` async.
- S2. `PdfClient` con un único `httpx.AsyncClient` (creado en el `lifespan` o como dependencia), lectura en stream con tope de respuesta como constante (P12); errores → `PdfServiceError`.
- S3. Todos los llamadores hacen `await` del renderer (sin `asyncio.to_thread`); fakes de test async; se mantiene el 503.
- S4. pdfgenerator: `limit_concurrency` en uvicorn (constante), middleware de tamaño de US-SEC-06, bind documentado (nunca `0.0.0.0`). Token compartido solo si pasa a otro host (YAGNI hoy).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Relevar los llamadores del renderer y cuáles bloquean hoy (con CodeGraph) | nota en el Log | — | Lista de llamadores con "usa `to_thread`" sí/no | pending |
| T2 | domain | Puertos async (S1) | `domain/pdf.py` | T1 | Unit de dominio verdes | pending |
| T3 | data | `PdfClient` async con tope (S2) | `data/pdf/client.py`, `main.py` (`lifespan`) o dependencia | T2, P12 | Unit con `httpx.MockTransport`: respuesta mayor al tope → `PdfServiceError`; timeout → `PdfServiceError`; un solo cliente por proceso | pending |
| T4 | api | Llamadores con `await` y fakes async (S3) | routers de `pdf`, `budgets`, `orders`, `products`, `invoicing`; fakes en `tests/` | T3 | Integración con fake async verde; pdfgenerator caído → 503 `problem+json` | pending |
| T5 | pdfgenerator | `limit_concurrency` y middleware de tamaño (S4) | `pdfgenerator/src/pdfgenerator/server.py` | US-SEC-06, P12 | Test: body sobre el tope → 413 | pending |
| T6 | docs | Bind del pdfgenerator documentado | README o `security.md` | P1 | Dice dónde corre y que nunca escucha en `0.0.0.0` | blocked (P1) |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` verde en `backend/` y en `pdfgenerator/`.
- [ ] Ningún `httpx` síncrono en `data/pdf/`; tope y concurrencia como constantes.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de US-SEC-06 (reusa su middleware).
- T6 espera D1; el resto no.
- Toca muchos routers: coordinar con US-SEC-05, 06 y 07.

## Preguntas abiertas

- P12: ¿qué tope de respuesta (el diseño dice "por ejemplo 20 MB") y qué `limit_concurrency` usamos? Dado que `pdf/router.py` ya usa `to_thread`, ¿mantenemos la prioridad de esta US?
- P1 (D1): dónde corre pdfgenerator en producción.

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master. Diferencia con el diseño: `pdf/router.py` ya delega el render a un thread.
