# US-SEC-14 — Validación de entrada en todos los schemas

Objetivo: que todo body que recibe la API rechace campos de más y textos sin tope, y que un test lo vigile para los endpoints nuevos.
Branch: sugerida `fix/us-sec-14-validacion-schemas`, **sobre `main` con #117, #119 y los PRs de sabores (#126, #129-#132) mergeados** (tocan los mismos schemas). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`.
Capas: backend + docs. Un solo PR. Esfuerzo: M. Riesgo: medio.
Medida de Gaspar: 5 "Validá lo que escriben".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que la API rechace lo que no corresponde en cualquier formulario
PARA que nadie meta datos de más o textos gigantes en la base.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 5.
- `docs/specs/security.md` §8 (`extra="forbid"`) y §14 (allow-lists, largos máximos, montos, cantidades).
- Decisión: 422 para validación (#109).
- Ya cubierto por PRs abiertos (no se repite):
  - US-SEC-04, #117: `LeadCreateRequest` con `extra="forbid"`, `EmailStr` y honeypot.
  - US-SEC-06, #119: orden de portal (`extra="forbid"`, topes de ítems, cantidades y textos), tope de body y uploads.
- Código verificado en `main` (`c6f2c36`), ejemplos de lo que falta:
  - `backend/src/api/v1/cart/schemas.py`: `CartItemCreate` y `CouponApply` sin `extra="forbid"`; `product_id` y `code` sin largo máximo.
  - `backend/src/api/v1/business_applications/schemas.py`: `BusinessApplicationCreate` con `extra="forbid"` pero sin largos en nombre, apellido, DNI, calle y ciudad.
  - `backend/src/api/v1/profile/schemas.py`: `ProfileUpdate` sin largos máximos.
  - Bien hechos y de referencia: `tenant/schemas.py`, `customers/schemas.py` (`AddressCreate`).
  - Resto por revisar: `admin`, `budgets`, `calc`, `coupons`, `customers`, `imports`, `ingredients`, `invoicing`, `order_window`, `pricing`, `products`, `settings`, `whatsapp`.

## Specs

- S1. Todo modelo de request (body) tiene `extra="forbid"`.
- S2. Todo campo de texto de un request tiene `max_length`; los ids, 36. Los valores cerrados son `Literal` o `Enum`. Los montos usan `Money`/`Qty`/`Pct` de `api/v1/money.py`.
- S3. Un test recorre el OpenAPI y falla si un body no tiene `additionalProperties: false` o si un string no tiene `maxLength`. Las excepciones van en una lista explícita dentro del test, cada una con su motivo.
- S4. Los largos nuevos salen de las columnas de la base (`data/models.py`) o de §14 (`name ≤ 120`, `notes ≤ 2000`, `description ≤ 5000`). Si un campo no tiene ninguna de las dos fuentes, se pregunta.
- S5. Los mensajes de error siguen la convención de #108/#109.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Meta-test sobre el OpenAPI (S3) | `backend/tests/integration/api/test_request_schemas_hardening.py` (nuevo) | — | Rojo en `main` con la lista de modelos que fallan | pending |
| T2 | backend | Carrito y cupón (S1, S2) | `backend/src/api/v1/cart/schemas.py`, tests de carrito | sabores #129/#130 | Campo extra → 422; `product_id` de 37 caracteres → 422; `code` de más del tope → 422 | pending |
| T3 | backend | Solicitud de negocio y perfil (S1, S2) | `backend/src/api/v1/business_applications/schemas.py`, `backend/src/api/v1/profile/schemas.py`, tests | — | Topes por campo con test de borde (tope ok, tope+1 → 422) | pending |
| T4 | backend | Schemas de admin y catálogo (S1, S2) | `schemas.py` de `admin`, `budgets`, `calc`, `coupons`, `customers`, `imports`, `ingredients`, `invoicing`, `order_window`, `pricing`, `products`, `settings`, `whatsapp` | sabores #126, #131, #132 | El meta-test de T1 pasa a verde sin excepciones sin motivo | pending |
| T5 | frontend | Revisar que los formularios no manden campos que ahora dan 422 | `frontend/src/modules/*/service.ts`, `frontend/src/services/*` | T2-T4 | `npm test` y e2e verdes; ningún flujo existente da 422 | pending |
| T6 | docs | `security.md` §8 y §14 | `docs/specs/security.md` | T1-T4 | Texto alineado con el meta-test | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `uv run pytest -q`, e2e y `npm test` verdes.
- [ ] Meta-test verde; cada excepción con motivo escrito.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #117, #119 y sabores (#126, #129, #130, #131, #132), que editan `leads`, `orders`, `products`, `cart` y `budgets`.

## Preguntas abiertas

- Si un campo no tiene tope en la base ni en §14 (por ejemplo el formato del DNI en la solicitud de negocio), se pregunta a Gaspar antes de fijarlo.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 5 de Gaspar.
