# US-UNI-03 — Redondear solo el total

Objetivo: que los costos se calculen con todos los decimales y se redondee una sola vez, al final. Hoy el costo por gramo se redondea a centavos antes de multiplicar: un material de $1234 el kilo da $1,23 por gramo, y 500 g cuestan $615 en vez de $617. Además cada línea y cada paso del desglose se redondean por separado.
Branch: sugerida `fix/us-uni-03-redondeo-total`, **sobre `main` con US-UNI-01 mergeada**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + api) + frontend + docs. Esfuerzo: M.
**Cambia precios. No se implementa hasta que Gaspar cierre PR1 a PR4.**

## Historia

COMO administradora de Toscana
QUIERO que el costo de mis productos no pierda centavos en cada paso del cálculo
PARA cobrar lo que realmente me cuesta hacerlos.

## Fuente de verdad

- Propuesta de improver-product pasada por Gaspar el 2026-12-24, punto 3: "todos los decimales y redondear solo el total. Cambia precios: decisión de Gaspar antes de implementar".
- Specs: `docs/specs/p02_ingredients.md` §P2-CC (`unit_cost` con `ROUND_HALF_UP` a centavos), `docs/specs/p04_product_detail.md` §P4-CC (motor). `odd/tasks/cost-calculator.md` B9 pedía paridad exacta con `pricing.js` de la app de origen, redondeando a centavos.
- Código verificado en `main` (2704169, 2026-12-24):
  - `backend/src/domain/calc_material.py:28-30` `compute_unit_cost` cuantiza a centavos. El dominio trabaja en pesos (`router.py` hace `cents_to_decimal` al crear el material).
  - `backend/src/domain/calc_product.py`: `calc_material_line_cost`, `calc_labor_line_cost` y `calc_extra_line_cost` (l. 43-58) redondean cada línea; `calc_product_pricing` (l. 78-111) redondea el costo total, el precio antes de descuento, la ganancia, el descuento, la ganancia ajustada, el IVA y el final; `compute_costs` (l. 138) aplica `rounding_mode` al final.
  - `backend/src/domain/pricing.py:70` `cost_of_quantity` redondea cada línea; `calculate_price` (l. 117-165) redondea merma, mano de obra, gas y final antes de `round_to_step`. Lo usan `product_price.py`, `order_pricing.py`, `budget_pricing.py`, `pricing_service.py` y `use_cases/product_assembly.py`: son los precios de la tienda, de pedidos y de presupuestos.
  - `backend/src/api/v1/money.py`: la API manda montos en centavos enteros (`Money`); `unit_cost` de `MaterialResponse` sale redondeado a centavos.
  - `frontend/src/components/calc/ProductLines.tsx:36` `computeLinePreviews` usa `mat.unit_cost` (ya redondeado por la API).
  - `order_items.unit_price` y `budget_items.unit_cost`/`unit_selling` guardan el precio en la fila (`data/models.py` l. 878, 361-362).

## Specs

- S1. Costo unitario del material: `compute_unit_cost` sin cuantizar; se guarda con todos los decimales (la columna es texto, US-UNI-04 define la escala). El historial de costos también.
- S2. Líneas de la calculadora (material, mano de obra, extra): sin redondeo. El snapshot de la línea guarda el valor completo.
- S3. Motor de la calculadora: todo el cálculo con los valores completos; se redondea a centavos (`ROUND_HALF_UP`) solo el precio final, y después se aplica `rounding_mode`. Los montos del desglose se muestran redondeados a centavos según PR2.
- S4. Precios de la tienda (`pricing.py`): según PR1. Con la recomendación, `cost_of_quantity` deja de redondear por línea y `calculate_price` redondea solo el final antes de `round_to_step`.
- S5. API: el contrato no cambia (montos en centavos enteros). Los valores con más decimales se redondean solo al serializar.
- S6. Vista previa del editor: calcula el costo de la línea con `purchase_total_price / package_quantity` (que la API ya devuelve exactos) en vez de `unit_cost` redondeado, para dar lo mismo que el servidor.
- S7. Fuera de alcance: tipos de columna (US-UNI-04), `rounding_mode` y `round_step` (no cambian), pedidos y presupuestos ya guardados.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Costo unitario con todos los decimales (S1) | `backend/src/domain/calc_material.py`, `backend/tests/unit/domain/test_calc_material.py` | US-UNI-01, PR1 a PR3 | Unit: $1234 / 1000 g → 1,234 exacto; $1000 / 3 → valor completo, no 333,33; `status` sin cambios | pending |
| T2 | backend (domain) | Líneas y motor sin redondeos intermedios (S2, S3) | `backend/src/domain/calc_product.py`, `backend/tests/unit/domain/test_calc_product.py` | T1 | Unit: 500 g de un material de $1234/kg → línea 617 exacto y `product_total_cost` 617,00 (hoy 615,00); 3 líneas de $0,333… suman sin perder centavos; el final se redondea una vez y después `rounding_mode` (los 4 modos); desglose según PR2; los casos de paridad con `pricing.js` se reemplazan por los nuevos esperados (PR3) | pending |
| T3 | backend (domain) | Precios de la tienda sin redondeo por línea (S4, PR1) | `backend/src/domain/pricing.py`, `backend/tests/unit/domain/test_pricing.py`, `test_pricing_service.py` | PR1 | Unit: dos líneas de 0,005 suman 0,01 (hoy 0,02); el final se redondea a centavos y después a `round_step`; con `round_step` 100, un caso que hoy da 1200 sigue en 1200 y uno en el límite cambia de escalón, documentado en el test. Si PR1 = solo calculadora, esta tarea no se hace | pending |
| T4 | backend (data) | Persistir sin truncar | `backend/src/data/repositories/calc/sql_calc_material_repository.py`, `sql_calc_product_repository.py`, tests de integración | T1, T2 | Integración: guardar y leer un material de $1234 / 1000 g devuelve 1,234 en el dominio; una línea guarda su valor completo; nada se cuantiza al escribir | pending |
| T5 | backend (api) | Redondeo solo al serializar (S5) | `backend/src/api/v1/calc/router.py`, tests de integración de materiales y productos | T4 | Integración: el material de $1234 / 1000 g responde `unit_cost` 123 (centavos); el producto con 500 g responde `product_total_cost` 61700 y no 61500; el contrato (nombres y tipos) no cambia | pending |
| T6 | frontend | Vista previa igual al servidor (S6) | `frontend/src/components/calc/ProductLines.tsx` (+ test) | T5 | Vitest: `computeLinePreviews` da 617 para 500 g de un material de `purchase_total_price` 123400 centavos y `package_quantity` 1000 (en g); material incompleto sigue en 0 | pending |
| T7 | docs | Specs y plan al día | `docs/specs/p02_ingredients.md` §P2-CC, `docs/specs/p04_product_detail.md` §P4-CC, `odd/tasks/cost-calculator.md` (nota en el Log: la paridad con `pricing.js` se deja según PR3), y, si PR1 incluye la tienda, la spec que describe `POST /pricing/preview` (ubicarla con CodeGraph al implementar) | T2, T3 | Las specs dicen dónde se redondea (solo el final) y cómo se muestran los montos del desglose; nada más cambia | pending |
| T8 | gate | Puerta final del PR | — | T1 a T7 | Backend y frontend verdes; los tests modificados son solo los que esperaban valores redondeados en pasos intermedios, y el PR los lista; CI verde | pending |

## DoD

- [ ] PR1 a PR4 cerradas por Gaspar y anotadas en el Log antes de empezar.
- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] `Decimal` con `ROUND_HALF_UP` en el único redondeo; nunca `float` en el backend.
- [ ] El PR lista los tests cuyo valor esperado cambió, con el valor de antes y el de después.
- [ ] Specs actualizadas (T7).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Después del deploy: recálculo según PR4.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por las decisiones PR1 a PR4** y por US-UNI-01 (mismo motor, `calc_product.py`).
- **#115 (US-SEC-07, abierto)** toca `backend/src/api/v1/calc/router.py`: ir después de su merge o rebasear.
- #178 (redondeo terminado en 99) ya está en `main` (`apply_rounding`, l. 114-135); esta US no lo toca.
- Va antes de US-UNI-04, que necesita saber cuántos decimales guardar.

## Preguntas abiertas

Todas para Gaspar, antes de implementar.

- PR1. Alcance: ¿solo la calculadora o también los precios de la tienda (`pricing.py`, que usan la tienda, los pedidos y los presupuestos)? Recomendación: **las dos**, como dice la propuesta. Efecto en la calculadora: el costo de cada material sube o baja hasta medio centavo por unidad de uso, multiplicado por la cantidad (500 g de un material de $1234/kg pasan de $615 a $617). Efecto en la tienda: el precio antes del redondeo cambia unos centavos; con el redondeo a $100 de hoy la mayoría de los precios queda igual y solo los que caen cerca del límite saltan $100. Como los precios de la tienda no se guardan, el cambio se ve apenas se despliega. Pedidos y presupuestos ya guardados no cambian: tienen su precio en la fila.
- PR2. Desglose: ¿cómo se muestran ganancia, descuento e IVA? Recomendación: se calculan con todos los decimales y se muestran redondeados a centavos; el final se redondea una sola vez. Efecto: la suma de los montos mostrados puede diferir del final en $0,01. Alternativa: redondear cada monto y que el final sea la suma (cuadra siempre, pero vuelve a perder centavos en el desglose).
- PR3. Paridad con la app de origen: la calculadora se hizo para dar exactamente lo mismo que `pricing.js` (B9). Con este cambio deja de coincidir en centavos. Recomendación: aceptarlo.
- PR4. Productos ya cargados: el listado, el dashboard y la lista de precios usan los costos de línea guardados, así que no cambian hasta que se recalculan. Recomendación: correr "Recalcular todo" una vez después del deploy. Efecto: se recalculan solo los productos activos, y cada uno cuyo precio final cambie suma una versión nueva en su historial. Los borradores y archivados cambian cuando se recalculen uno por uno.

## Log

- L1 (2026-12-24): backlog creado por el Scrum Master desde la propuesta de improver-product y `main` @ 2704169. Verificado en código el caso de la propuesta: el dominio trabaja en pesos, `compute_unit_cost` cuantiza a 0,01 y 500 × 1,23 = 615,00 contra 617,00 exacto. 8 tareas en un PR FE + BE; bloqueado por PR1 a PR4.
