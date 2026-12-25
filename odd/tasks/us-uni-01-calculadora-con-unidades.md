# US-UNI-01 — La calculadora convierte unidades

Objetivo: que en la calculadora de costos un material comprado en kg (o L) se pueda usar en g (o ml) en un producto y el costo de la línea salga bien. Hoy la cantidad de la línea se multiplica por el costo unitario sin mirar la unidad: si el material es "$5000 el kg" y la línea dice 500 pensando en gramos, el costo da $2.500.000 en vez de $2.500 (1000 veces más).
Branch: sugerida `fix/us-uni-01-calculadora-unidades`, **sobre `main` con US-UNI-02 mergeada**. Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`; `npx eslint src`, `npx tsc --noEmit`, `npm test`, `npm run build`.
Capas: backend (domain + data + db + api) + frontend + docs. Esfuerzo: L. Rol: solo admin (como toda la calculadora).

## Historia

COMO administradora de Toscana
QUIERO elegir la unidad de cada material y la unidad en que lo uso en cada producto
PARA que el costo del producto salga bien aunque compre por kilo y use por gramo.

## Fuente de verdad

- Propuesta de improver-product pasada por Gaspar el 2026-12-24, punto 1: "usar las mismas 5 unidades (kg, g, L, ml, unidad) y la conversión de `domain/pricing.py`".
- Specs: `docs/specs/p02_ingredients.md` §P2-CC (materiales), `docs/specs/p04_product_detail.md` §P4-CC (líneas y motor), `docs/specs/api_endpoints.md` §FASE CC. Plan original: `odd/tasks/cost-calculator.md` (B8, B9, F2, F3) y `odd/tasks/calc-money-and-editor-fixes.md`.
- Código verificado en `main` (2704169, 2026-12-24):
  - `backend/src/domain/calc_material.py`: `unit_of_measure` es texto libre de hasta 20 caracteres (l. 9, 49, 77-84); `compute_unit_cost` (l. 18) = `purchase_total_price / package_quantity`, es decir costo por unidad del material.
  - `backend/src/domain/calc_product.py`: `calc_material_line_cost(quantity_used, unit_cost)` (l. 43) multiplica sin unidad; `CalcProductMaterialLine` (l. 173) guarda `unit_of_measure_snapshot` pero no tiene unidad de uso; `resolve_material_line` (l. 317) y `recalculate_product` (l. 355).
  - `backend/src/api/v1/calc/schemas.py`: `MaterialCreate`/`MaterialUpdate.unit_of_measure: str | None` (l. 244, 265); `ProductLineMaterialIn` solo tiene `material_id` y `quantity_used` (l. 332); `ProductLineMaterialOut` devuelve `unit_of_measure_snapshot` (l. 469).
  - `backend/src/data/models.py`: `CalcMaterialORM.unit_of_measure` (l. 555) y `CalcProductMaterialORM` (l. 624-638) en `String`.
  - `frontend/src/components/calc/MaterialForm.tsx` y `MaterialsAbm.tsx` (unidad como texto), `ProductLines.tsx` (`computeLinePreviews`, l. 36: vista previa `costo unitario × cantidad`), `ProductEditor.tsx`, `frontend/src/types/calc.ts`.
  - Ninguno de estos componentes está en `odd/elyx/design/sync.json`.

## Specs

- S1. Unidad del material: `unit_of_measure` acepta solo una de las 5 unidades de `Unit` (US-UNI-02), sin distinguir mayúsculas y guardada en forma canónica, o `null`. Otro texto → 422 con la lista de unidades válidas.
- S2. Unidad de uso por línea: cada línea de material tiene `unit` (nuevo). Si no se manda, vale la unidad del material. Tiene que ser de la misma familia que la unidad del material (peso con peso, volumen con volumen, unidad con unidad); otra familia → 422 que nombra las dos unidades. Si el material no tiene unidad, la línea tampoco (`unit` distinto de `null` → 422).
- S3. Costo de la línea = cantidad convertida de `unit` a la unidad del material × costo unitario del material, con la conversión de `Unit`. Sin unidad (material sin unidad): igual que hoy. El redondeo queda como hoy (a centavos por línea); cambiarlo es US-UNI-03.
- S4. La línea guarda su `unit` junto al snapshot. `recalculate` y `recalculate-all` respetan la `unit` de cada línea.
- S5. Cambiar la unidad de un material usado en productos: dentro de la misma familia se permite (las líneas convierten solas al recalcular); a otra familia → 409 con la cantidad de productos afectados, como el 409 del borrado (PU3, recomendación aplicada).
- S6. Migración `backend/migrations/NNNN_calc_units.sql` (próximo libre en `main` al implementar; hoy 0033 está reservado por US-BAJA-01, así que 0034 o mayor): (a) `calc_materials.unit_of_measure`: si coincide sin distinguir mayúsculas con una de las 5 → forma canónica; si no → según PU2 (recomendación: `NULL`); (b) agrega `calc_product_materials.unit` y lo llena con la unidad canónica del snapshot o `NULL`. Ningún costo guardado cambia con la migración.
- S7. Frontend: la unidad del material es un select con las 5 unidades y "Sin unidad"; cada línea de material tiene un select con las unidades de la familia del material, por defecto la del material. La vista previa del editor convierte igual que el servidor.
- S8. Fuera de alcance: redondeo (US-UNI-03), tipos de columna (US-UNI-04), corregir a mano productos ya cargados con la cantidad en otra unidad (ver "Después del deploy").

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend (domain) | Material con unidad válida o `None` (S1) | `backend/src/domain/calc_material.py`, `backend/tests/unit/domain/test_calc_material.py` | US-UNI-02 | Unit: `"kg"`, `"KG"`, `"l"` → canónico; `None` válido; `"kilo"`, `"paquete"` → `ValueError` con la lista; `unit_cost` y `status` sin cambios | pending |
| T2 | backend (domain) | Línea con unidad de uso y conversión (S2, S3, S4) | `backend/src/domain/calc_product.py`, `backend/tests/unit/domain/test_calc_product.py` | T1 | Unit: material $5000/kg + línea 500 g → $2500,00; material $1,20/g + línea 2 kg → $2400,00; L con ml; `unidad` con `unidad`; línea sin `unit` → unidad del material; kg con ml o con `unidad` → `ValueError`; material sin unidad + línea sin unidad → igual que hoy; `recalculate_product` conserva la `unit`; los casos existentes (sin unidad) dan los mismos valores | pending |
| T3 | backend (db) | Migración de unidades y columna `unit` en líneas (S6) | `backend/migrations/NNNN_calc_units.sql` (nuevo), `backend/src/data/models.py` (`CalcProductMaterialORM.unit`), `backend/tests/integration/data/test_migration_NNNN.py` (nuevo, patrón de `test_migration_0024.py`) | PU2 | Test de migración: `"Kg"` → `"kg"`, `"l"` → `"L"`, `"paquete"` y `""` → `NULL` (PU2), `NULL` sigue `NULL`; cada línea queda con la unidad canónica de su snapshot o `NULL`; `line_total_cost`, `unit_cost_snapshot` y `unit_cost` sin cambios; número tomado de `main` el día de implementar (≥ 0034) | pending |
| T4 | backend (data) | Repositorios leen y escriben `unit` | `backend/src/data/repositories/calc/sql_calc_material_repository.py`, `backend/src/data/repositories/calc/sql_calc_product_repository.py`, tests de integración del repositorio | T2, T3 | Integración: crear y leer producto con líneas en g sobre material en kg devuelve la `unit`; reemplazo de líneas en PATCH la conserva | pending |
| T5 | backend (api) | Schemas y endpoints (S1, S2, S5) | `backend/src/api/v1/calc/schemas.py`, `backend/src/api/v1/calc/router.py`, `backend/tests/integration/api/` (suites de materiales y productos de la calculadora) | T4 | Integración: `POST/PATCH /calc/materials` con unidad fuera de las 5 → 422; `POST/PATCH /calc/products` con línea en g sobre material en kg → `line_total_cost` y `costs` convertidos; familia distinta → 422; respuesta con `unit` en cada línea; PATCH de material de kg a g usado en productos → 200; de kg a `unidad` usado → 409 con `impacted_products`; `recalculate` y `recalculate-all` convierten; 401 sin sesión y 403 no admin como hoy; schemas con `extra="forbid"` | pending |
| T6 | frontend | Tipos, servicio y formulario de material (S7) | `frontend/src/types/calc.ts`, `frontend/src/services/calcMaterialsService.ts`, `frontend/src/components/calc/MaterialForm.tsx`, `frontend/src/components/calc/MaterialsAbm.tsx` (+ tests) | T5 | Vitest: el select ofrece las 5 unidades de `units.generated.ts` y "Sin unidad"; el payload manda la unidad canónica o `null`; un material viejo con unidad `null` se edita sin error; el 409 de cambio de familia muestra un toast con la cantidad de productos | pending |
| T7 | frontend | Unidad por línea y vista previa con conversión (S7) | `frontend/src/components/calc/ProductLines.tsx`, `frontend/src/components/calc/ProductEditor.tsx` (+ tests) | T6 | Vitest: al elegir un material en kg el select de la línea ofrece kg y g y arranca en kg; material en `unidad` solo ofrece `unidad`; material sin unidad no muestra select; `computeLinePreviews` da 2500 para 500 g de un material de $5000/kg (mismo caso que T2); el payload manda `unit`; en edición, las líneas cargan su `unit` | pending |
| T8 | docs | Specs al día | `docs/specs/p02_ingredients.md` §P2-CC, `docs/specs/p04_product_detail.md` §P4-CC, `docs/specs/api_endpoints.md` §FASE CC | T5 | Las specs describen las 5 unidades del material, la `unit` de la línea, la regla de familia, el 422 y el 409; nada más cambia | pending |
| T9 | gate | Puerta final del PR | — | T1 a T8 | Backend y frontend verdes como en Runners; tests existentes modificados solo donde esperaban unidad de texto libre; CI verde | pending |

## DoD

- [ ] TDD por tarea; unit de dominio > 90 %.
- [ ] Backend: `uv run pytest -q` y e2e verdes. Frontend: eslint, `tsc --noEmit`, `npm test` y build verdes.
- [ ] La conversión sale de `domain/units.py` (US-UNI-02); ninguna tabla de factores nueva en la calculadora ni en el frontend.
- [ ] Migración con su test y número libre en `main`; ningún costo guardado cambia al migrar.
- [ ] Specs actualizadas (T8).
- [ ] Un PR (FE + BE), CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Después del deploy

- Los productos ya cargados con la cantidad en otra unidad que la del material (por ejemplo 500 "pensando en gramos" sobre un material en kg) siguen dando el costo de hoy: la migración no puede saber qué quiso decir quien los cargó. Hay que abrirlos, elegir la unidad de la línea y guardar.
- Antes de migrar, esta consulta muestra qué unidades de texto libre hay en la base y cuántos materiales tiene cada una:

```sql
SELECT unit_of_measure, count(*) FROM calc_materials GROUP BY unit_of_measure ORDER BY 2 DESC;
```

## Dependencias

- **Bloqueada por US-UNI-02** (usa `Unit`).
- PU2 se necesita antes de T3 (la migración).
- **#115 (US-SEC-07, abierto)** toca `backend/src/api/v1/calc/router.py`: ir después de su merge o rebasear.
- Migraciones: `main` llega a 0032; 0033 reservado por US-BAJA-01 (#173). Tomar el próximo libre en `main`.
- US-UNI-03 cambia el mismo motor (`calc_product.py`): va después de esta.

## Preguntas abiertas

- PU2 (para Gaspar, necesaria antes de migrar): ¿qué pasa con los materiales que hoy tienen una unidad que no es ninguna de las 5 (por ejemplo "paquete" o "kilo")? Recomendación: quedan **sin unidad** (`NULL`). Efecto: el material y sus productos siguen costando lo mismo que hoy, pero esas líneas no convierten hasta que se le ponga una unidad al material. Alternativa: la migración se detiene y lista esos materiales para corregirlos a mano antes.
- PU3 (técnica, recomendación aplicada): cambiar la unidad de un material usado en productos a otra familia (de kg a `unidad`) → 409. Dentro de la misma familia se permite.

## Log

- L1 (2026-12-24): backlog creado por el Scrum Master desde la propuesta de improver-product y `main` @ 2704169. 9 tareas en un PR FE + BE. Verificado en código que la línea de material no tiene unidad de uso y que la vista previa multiplica sin convertir.
