# US-UNI-04 — Tipos numéricos y restricciones en la base

Objetivo: que la base de datos guarde unidades, cantidades, stock y precios con tipos de verdad (`NUMERIC` y unidades con `CHECK`) en vez de texto sin restricciones, para que un valor inválido no pueda entrar aunque falle una validación del backend.
Branch: sugerida `feat/us-uni-04-numeric-db`, **sobre `main` con US-UNI-03 mergeada**. Delivery: ask-on-risk. Runners: `uv run pytest -q` (con Postgres), `python backend/e2e/run.py`.
Capas: db + backend (data) + docs. Esfuerzo: L.
**Migra datos reales. No se implementa hasta que Gaspar cierre PD1 a PD4.**

## Historia

COMO administradora de Toscana
QUIERO que la base rechace un stock, un precio o una unidad inválidos
PARA no descubrir un dato roto recién cuando falla un cálculo.

## Fuente de verdad

- Propuesta de improver-product pasada por Gaspar el 2026-12-24, punto 4: "Numeric + CHECK de unidades; migración con datos reales: decisión de Gaspar antes de implementar".
- `docs/adr/0003-atomic-writes-without-unit-of-work.md` (escrituras en un commit); `AGENTS.md` "Known traps" (migraciones SQL numeradas, una vez por base; los tests crean tablas con `Base.metadata.create_all`).
- Código verificado en `main` (2704169, 2026-12-24), `backend/src/data/models.py`. En texto (`String` o `Text`) sin restricciones:
  - Inventario y recetas: `ingredients.unit`, `price_per_unit`, `stock_qty`, `low_stock_threshold` (l. 153-156); `stock_movements.qty_delta` (l. 172); `recipe_items.qty`, `unit` (l. 226-227); `variant_recipe_items.qty`, `unit` (l. 287-288).
  - Ajustes: `business_settings` `hourly_rate`, `margin_pct`, `round_step`, `gas_pct`, `waste_pct`, `urgent_surcharge_pct`, `consumer_markup_pct` (l. 130-136); `calc_settings` tres porcentajes (l. 414-416).
  - Calculadora: `calc_materials` `unit_of_measure`, `purchase_total_price`, `package_quantity`, `unit_cost` (l. 555-565); `calc_material_cost_history` (l. 587-588); `calc_products` porcentajes (l. 605-607); líneas de material, mano de obra y extras (l. 635-666); `calc_product_versions` seis montos (l. 685-690); `calc_default_costs` (l. 700-701).
  - Documentos emitidos: `budgets.margin_pct`, `budget_items.unit_cost`, `unit_selling` (l. 337, 361-362); `orders.discount_amount`, `margin_pct`, `order_items.unit_price` (l. 831, 842, 878); `invoices.imp_total`, `invoice_items.precio_unit` (l. 1101, 1133).
- `backend/src/data/repositories/sql_ingredient_repository.py` convierte con `Decimal(orm.stock_qty)` al leer e importa `REAL` de SQLAlchemy.
- Migraciones: `main` llega a `0032_products_image_placeholder.sql`; 0033 reservado por US-BAJA-01 (#173); US-UNI-01 toma el siguiente.

## Specs

- S1. Alcance de tablas: según PD1. Con la recomendación: inventario y recetas, ajustes y calculadora. Pedidos, presupuestos y facturas quedan como están.
- S2. Tipos según PD3. Con la recomendación: montos en pesos `NUMERIC(14,2)`; costos unitarios y snapshots de costo unitario `NUMERIC(20,6)` (por US-UNI-03); cantidades y stock `NUMERIC(14,3)`; porcentajes `NUMERIC(6,2)`.
- S3. `CHECK`: unidades en (`'kg'`, `'g'`, `'L'`, `'ml'`, `'unidad'`), las mismas de `Unit` (US-UNI-02), y en la calculadora también `NULL`; precios, costos, cantidades de receta y stock `>= 0`; `stock_movements.qty_delta` sin restricción de signo; porcentajes entre 0 y el máximo que ya valida el dominio (por ejemplo `margin_pct` 0-200 en `PricingSettings`, 0-100 en `BusinessSettings`: se toma el de la columna).
- S4. Datos inválidos al migrar: según PD2. Con la recomendación: la migración primero revisa cada columna y, si encuentra un valor que no convierte, que viola un `CHECK` o que tiene más decimales que la escala, **se detiene sin cambiar nada** y lista tabla, id, columna y valor. Junto a la migración va una consulta de diagnóstico que lista lo mismo sin migrar.
- S5. ORM: las columnas pasan a `Numeric(asdecimal=True)` con la misma escala; los repositorios dejan de convertir texto a `Decimal` a mano y comparan en SQL con números, no con casteos a `REAL`.
- S6. Fuera de alcance: cambiar reglas de negocio, tablas fuera de PD1, el contrato de la API.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | db | Consulta de diagnóstico (S4) | `backend/migrations/NNNN_numeric_columns_check.sql` (nuevo, solo `SELECT`), `backend/tests/integration/data/test_migration_NNNN.py` (nuevo) | PD1 a PD3 | Integración (Postgres): con filas sembradas `"abc"`, `"-1"`, `"1.2345"` en una columna de escala 3 y unidad `"Kg"`, la consulta lista cada una con tabla, id, columna y valor; con datos válidos devuelve 0 filas; no modifica nada | pending |
| T2 | db | Migración de tipos y `CHECK` (S1 a S4) | `backend/migrations/NNNN_numeric_columns.sql` (nuevo, número libre en `main` al implementar), mismo test | T1 | Integración (Postgres): datos válidos → columnas `numeric` con la escala de PD3 y los `CHECK` de S3, valores iguales a los de antes; con un solo valor inválido → la migración falla (PD2), el mensaje lista la fila y **ninguna** tabla cambió; segunda corrida sobre una base ya migrada no rompe; corre con el rol dueño de las tablas (ver `0027_restrict_app_role.sql`) | pending |
| T3 | backend (data) | ORM con `Numeric` (S5) | `backend/src/data/models.py` | T2 | `Base.metadata.create_all` crea las mismas columnas que la migración (test que compara tipos y `CHECK` de las dos bases); `test_schema_bootstrap.py` verde | pending |
| T4 | backend (data) | Repositorios de inventario y recetas | `backend/src/data/repositories/sql_ingredient_repository.py`, `sql_product_repository.py` (y los de sabores), sus tests de integración | T3 | Integración: lectura y escritura dan los mismos `Decimal` que hoy; el filtro de stock bajo compara números (sin `REAL`); el ajuste concurrente de stock de #181 sigue verde; un `stock_qty` negativo escrito directo en SQL falla por el `CHECK` | pending |
| T5 | backend (data) | Repositorios de ajustes y calculadora | `backend/src/data/repositories/sql_settings_repository.py`, `backend/src/data/repositories/calc/*.py`, sus tests de integración | T3 | Integración: el costo unitario de $1234 / 1000 g se guarda y se lee como 1,234000 (escala de PD3); los listados con `?sort=cost` y `?sort=price` siguen dando el mismo orden; unidad `"Kg"` escrita directo en SQL falla por el `CHECK` | pending |
| T6 | docs | ADR y specs | `docs/adr/NNNN-numeric-columns.md` (nuevo, próximo número libre; 0004 reservado por US-BAJA), `docs/specs/security.md` si nombra la validación de entrada, `AGENTS.md` "Known traps" (cómo correr el diagnóstico antes de migrar) | T2 | El ADR registra PD1 a PD4 con fecha y quién decidió; AGENTS.md explica en una línea qué hacer si el diagnóstico encuentra filas | pending |
| T7 | gate | Puerta final del PR | — | T1 a T6 | `uv run pytest -q` con Postgres y e2e verdes; el PR incluye la salida del diagnóstico corrido sobre una copia de la base real (sin datos personales en el PR, solo conteos por columna) | pending |

## DoD

- [ ] PD1 a PD4 cerradas por Gaspar y anotadas en el Log antes de empezar.
- [ ] TDD por tarea.
- [ ] Migración con su test en Postgres; todo o nada.
- [ ] Diagnóstico corrido sobre una copia de la base real antes del merge, y filas inválidas corregidas a mano por Gaspar si las hay.
- [ ] Backup de la base (`pg_dump`) antes de migrar en producción (PD4).
- [ ] ADR y AGENTS.md actualizados (T6).
- [ ] Un PR, CI verde, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- **Bloqueada por PD1 a PD4**, por US-UNI-02 (lista de unidades del `CHECK`), US-UNI-01 (columna `unit` en líneas y unidades de materiales ya normalizadas) y US-UNI-03 (cuántos decimales guardar).
- Toca casi todo `data/models.py`: conviene ir cuando haya pocos PRs abiertos con cambios de modelos. Hoy (2026-12-24) ningún PR abierto toca `data/models.py` ni migraciones; US-BAJA-01 (#173) va a agregar la 0033.
- #181 (ajuste de stock concurrente) ya está en `main`; T4 tiene que mantener su test verde.

## Preguntas abiertas

Todas para Gaspar, antes de implementar.

- PD1. Alcance: ¿qué tablas pasan a `NUMERIC`? Recomendación: **inventario y recetas, ajustes y calculadora**. Pedidos, presupuestos y facturas quedan en texto: son documentos ya emitidos (las facturas con CAE de ARCA) y cambiarlos merece su propia US. Efecto: el riesgo de la migración queda en datos que se pueden volver a cargar.
- PD2. Datos inválidos: ¿qué hace la migración si encuentra un valor que no es número, es negativo o tiene una unidad fuera de las 5? Recomendación: **se detiene sin tocar nada y lista las filas**; se corrigen a mano y se vuelve a correr. Efecto: ningún stock ni precio cambia sin que lo veas, pero el deploy puede quedar esperando la corrección. Alternativa: convertir lo inválido a `NULL` o 0 y seguir (no se frena, pero cambia datos sin aviso).
- PD3. Decimales: recomendación: montos en pesos con 2 decimales, costos unitarios con 6, cantidades y stock con 3, porcentajes con 2. Efecto: un stock guardado hoy como "1.2345" no entra y cae en PD2 (Postgres lo redondearía sin avisar, por eso el diagnóstico lo detecta antes).
- PD4. Cuándo y cómo: recomendación: correr el diagnóstico sobre una copia de la base real antes del merge, hacer `pg_dump` y migrar fuera del horario de pedidos. Efecto: la base queda bloqueada unos segundos mientras cambia los tipos (el volumen de una sola pastelería es chico; no lo medí).

## Log

- L1 (2026-12-24): backlog creado por el Scrum Master desde la propuesta de improver-product y `main` @ 2704169. Columnas relevadas en `data/models.py`. 7 tareas en un PR de backend; bloqueado por PD1 a PD4.
