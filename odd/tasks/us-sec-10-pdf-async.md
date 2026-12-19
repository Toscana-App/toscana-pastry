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
| T1 | backend | Relevar los llamadores del renderer y cuáles bloquean hoy (con CodeGraph) | nota en el Log | — | Lista de llamadores con "usa `to_thread`" sí/no | done |
| T2 | domain | Puertos async (S1) | `domain/pdf.py` | T1 | Unit de dominio verdes | done |
| T3 | data | `PdfClient` async con tope (S2) | `data/pdf/client.py`, `main.py` (`lifespan`) o dependencia | T2, P12 | Unit con `httpx.MockTransport`: respuesta mayor al tope → `PdfServiceError`; timeout → `PdfServiceError`; un solo cliente por proceso | done |
| T4 | api | Llamadores con `await` y fakes async (S3) | routers de `pdf`, `budgets`, `orders`, `products`, `invoicing`; fakes en `tests/` | T3 | Integración con fake async verde; pdfgenerator caído → 503 `problem+json` | done |
| T5 | pdfgenerator | `limit_concurrency` y middleware de tamaño (S4) | `pdfgenerator/src/pdfgenerator/server.py` | US-SEC-06, P12 | Test: body sobre el tope → 413 | done |
| T6 | docs | Bind del pdfgenerator documentado | README o `security.md` | P1 | Dice dónde corre y que nunca escucha en `0.0.0.0` | blocked (D1) |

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
- L2 (2026-12-12): backend y pdfgenerator de T1-T5 en `fix/us-sec-10-pdf-async`, desde `main` (c6f2c36). TDD: tests en rojo primero, después la implementación.
  - T1 (relevado leyendo el código; CodeGraph no estaba disponible): los seis llamadores ya usaban `asyncio.to_thread`, así que A2 ("congela toda la API") no se cumplía en `main`. Lista: `orders/router.py` (`render_weekly`, `render_orders_export`), `budgets/router.py` (`render_budgets_export`), `products/router.py` (`render_pricelist`), `invoicing/router.py` (`render_invoice_arca`) y `pdf/router.py` (`render`). Lo que sí faltaba: el tope de respuesta, un cliente compartido y los límites del pdfgenerator. Cada `to_thread` además ocupaba un hilo del threadpool por render.
  - T2: `PdfRenderer.render` e `InvoicePdfRenderer.render_invoice_arca` son `async`.
  - T3: `PdfClient(base_url, http, max_response_bytes)` lee la respuesta en stream y corta al pasar `MAX_PDF_RESPONSE_BYTES`. HTTP distinto de 200, timeout, error de conexión o respuesta sobre el tope → `PdfServiceError` (se mantiene el 503 `problem+json` de `main.py`). Un solo `httpx.AsyncClient` por proceso en `api/v1/pdf/dependencies.py` (se crea al primer uso y se cierra en el `lifespan`); `get_pdf_client` y `get_invoice_pdf_renderer` lo comparten.
  - T4: los seis llamadores hacen `await` directo, sin `to_thread`; fakes de test async.
  - T5: `pdfgenerator/body_size.py` (copia del middleware de US-SEC-06; el paquete no depende del backend), tope `PDFGEN_MAX_REQUEST_BYTES` = 6 MiB y `uvicorn.run(..., limit_concurrency=PDFGEN_LIMIT_CONCURRENCY)` en `run()`.
  - P12, tomada con la recomendación del diseño y a confirmar por Gaspar:
    - Tope de respuesta 20 MiB. Los PDF más grandes de hoy (exportaciones de órdenes y presupuestos) son tablas de texto de pocos MB, así que deja unas 10 veces de margen y acota lo que la API guarda en memoria por pedido.
    - `limit_concurrency` = 8. Pasado ese número de pedidos abiertos, uvicorn responde 503 al instante en vez de encolar renders sin límite. Cubre una ráfaga real (algunos admins exportando a la vez) y acota la memoria en un VPS chico.
    - Tope de pedido del pdfgenerator 6 MiB, igual al de la API (US-SEC-06), para que nada que la API acepte sea rechazado ahí.
    - Sobre la prioridad: se mantiene. Aunque el render no bloqueaba, faltaban el tope y los límites.
  - Diferencia con el ODD: no depende de que US-SEC-06 esté mergeada, porque el middleware del pdfgenerator es una copia propia.
  - T6 sigue bloqueada por D1 (dónde corre pdfgenerator en producción). El bind por defecto sigue en `127.0.0.1`.
