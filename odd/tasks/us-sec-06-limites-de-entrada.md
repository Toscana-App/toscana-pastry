# US-SEC-06 — Límites de entrada

Estado: **hecha salvo T4** (espera P6). Rama `fix/us-sec-06-limites-de-entrada`.

Objetivo: que la API rechace bodies y archivos enormes sin cargarlos en memoria, y que la orden de portal tenga topes y no acepte campos de más.
Branch: sugerida `fix/us-sec-06-limites-de-entrada`. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: backend. Esfuerzo: M.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que la API rechace pedidos y archivos fuera de tamaño antes de procesarlos
PARA que nadie pueda tirar el servidor o cargar órdenes gigantes desde el portal.

## Fuente de verdad

- Diseño: G6 y US-SEC-06 (#20, #14, #22, #16). Decisión D5.
- Doble check: "A ajustar": mantener los códigos actuales de archivo grande, copiar la lectura por partes de comprobantes, middleware con `{"detail": "<español>"}` y 413, `/orders/mine` con `Query`.
- `docs/specs/security.md` §8 y §14.
- Código verificado en `main`:
  - `api/v1/imports/router.py:76`: `await file.read()` y después compara con 5 MB → 413 "El archivo supera 5 MB...".
  - `api/v1/products/router.py:564`: `await file.read()`; `image_service.validate_image` responde **422** `image_too_large` (no 413).
  - `api/v1/orders/router.py:1370-1380`: lectura por partes de 1 MB con tope (comprobantes). Patrón a copiar.
  - `api/v1/orders/schemas.py:90-105`: `PortalOrderItemRequest`/`PortalOrderCreateRequest` sin `max_length`, sin tope de items ni cantidad, sin `extra="forbid"`; `delivery_mode` y `payment_method` como `str`.
  - `api/v1/orders/router.py:571-573`: `/orders/mine` con `page_size: int = 20` sin `Query`.
  - `api/v1/ingredients/router.py:108`: `Ingredient(...)` fuera del `try` (un `ValueError` da 500). **El tope de líneas ya existe**: `ingredients/schemas.py:108` `max_length=500`.

## Specs

- S1. Middleware ASGI propio con `MAX_REQUEST_BYTES` (6 MiB): 413 si `Content-Length` lo supera y conteo del stream si no viene; responde `{"detail": "<texto en español>"}` (D5).
- S2. Orden de portal: `extra="forbid"`; `items` 1..50; `quantity` 1..999; `product_id` ≤36; `portion_note` ≤200; `delivery_address` ≤300; `coupon_code` ≤50; `payment_method` y `delivery_mode` como `Literal` con los valores que hoy acepta el código.
- S3. `/orders/mine`: `page_size` con `Query(default=20, ge=1, le=<máx. de P6>)`.
- S4. Uploads de imports e imagen leen por partes con tope, sin leer el resto. Se mantienen los códigos actuales: imports 413, imagen 422 `image_too_large`, comprobantes 422.
- S5. Import de ingredientes: `Ingredient` se construye dentro del `try`; el `ValueError` es error de esa línea.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Middleware de tamaño (S1) | archivo nuevo en `backend/src/api/` (junto a `rate_limit.py`), `main.py` | P7 | Integración: `Content-Length` > 6 MiB → 413 con `detail` en español; body chunked que pasa el tope → 413; body chico pasa | done |
| T2 | backend | Topes y `extra="forbid"` en la orden de portal (S2) | `api/v1/orders/schemas.py` | — | Integración por borde: 51 items, cantidad 1000, nota de 201, campo extra → 422; bordes exactos → 201 | done |
| T3 | backend (test) | Test de contrato con el payload real que arma el checkout del frontend | `tests/integration/api/test_orders_portal_api.py` | T2 | El payload del frontend (tomado de `frontend/src/components/checkout/` o su service) pasa la validación | done |
| T4 | backend | `/orders/mine` acotado (S3) | `api/v1/orders/router.py` | P6 | `page_size` sobre el máximo → 422 | blocked (P6) |
| T5 | backend | Lectura por partes en imports (S4) | `api/v1/imports/router.py` | — | Upload de 5 MB + 1 → 413 con el mismo mensaje de hoy | done |
| T6 | backend | Lectura por partes en imagen de producto (S4) | `api/v1/products/router.py` | — | Imagen de 5 MB + 1 → 422 `image_too_large` | done |
| T7 | backend | `ValueError` por línea en import de ingredientes (S5) | `api/v1/ingredients/router.py` | — | Nombre de 121 caracteres → 201 con error en esa línea y el resto importado | done |

## DoD

- [ ] TDD por tarea.
- [ ] `uv run pytest -q` y `python backend/e2e/run.py` verdes (el e2e de comprobantes >5 MiB → 422 sigue igual).
- [ ] Topes como constantes con nombre; mensajes en español.
- [ ] El desvío de paginación del resto de los listados (`le=100`, 500 en `products`) queda anotado para una US aparte, no se toca acá.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Sin US previa. US-SEC-10 reusa este middleware en pdfgenerator: va después.
- Comparte archivos con US-SEC-05 y US-SEC-07 (`orders/router.py`), US-SEC-07 (`products/router.py`) y US-SEC-09 (`imports/router.py`, `ingredients/router.py`): mergear en orden y rebasear.

## Preguntas abiertas

- P7 (D5): ¿confirmás el middleware de tamaño en la app (además del proxy, si limita)?
- P6: máximo de `page_size`: 200 (`AGENTS.md` de `main` y `api_endpoints.md` §0) o 100 (PR #107)?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master. Diferencias con el diseño: el tope de líneas del import de ingredientes ya existe (500) y la imagen grande hoy da 422, no 413.
- L2 (2026-12-12): implementación en `fix/us-sec-06-limites-de-entrada` (sobre `main`), todo menos T4.
  - P7 tomada con la recomendación del diseño, a confirmar por Gaspar: middleware de tamaño en la app, además de lo que limite el proxy.
  - T1: `api/v1/body_size.py`, `MaxBodySizeMiddleware` con `MAX_REQUEST_BYTES = 6 MiB`. 413 `{"detail": "El pedido supera el tamaño máximo permitido (6 MB)..."}` por `Content-Length` o contando el stream (chunked). Se registra antes de CORS para que el 413 lleve los headers de CORS. El error del stream es un `HTTPException` 413 para que FastAPI no lo convierta en 400 al parsear el body.
  - T2: `PortalOrderCreateRequest`/`PortalOrderItemRequest` con `extra="forbid"`, items 1..50, cantidad 1..999, `product_id` ≤36, `portion_note` ≤200, `delivery_address` ≤300, `coupon_code` ≤50, `payment_method` y `delivery_mode` como `Literal` (valores de `PaymentMethod`/`DeliveryMode`). Topes como constantes en `orders/schemas.py`. Cambios de comportamiento: un `delivery_mode` desconocido ya no cae a `delivery` sino 422; `payment_method` inválido da el 422 de Pydantic (antes `detail="invalid_payment_method"`; el frontend no lo lee). El test que mandaba `unit_price`/`product_name` en el item ahora espera 422.
  - T3: test de contrato con el payload de `StepReview.confirm` (entrega y retiro).
  - T5/T6: `api/v1/uploads.py::read_upload_capped` (lee de a 1 MiB y corta en tope + 1 byte). Imports y foto de producto lo usan con sus códigos de hoy (413 y 422 `image_too_large`); comprobantes pasaron a usar el mismo helper (antes tenían el bucle copiado).
  - T7: el `ValueError` del dominio al construir `Ingredient` es error de esa línea (nombre de 121 → 201, error en la línea 2).
  - Tests ajustados por el tope de 6 MiB: imagen grande de `test_product_image_api.py` pasa de 6 MiB a 5 MiB + algo; e2e `OVERSIZED_FILE` de comprobantes pasa de ~6 MiB a ~5,5 MiB (sigue dando 422, el caso de la DoD).
  - Desvío de paginación del resto de los listados (`le=100`, 500 en `products`): sin tocar, para una US aparte.
  - Pendiente: T4 (P6).
