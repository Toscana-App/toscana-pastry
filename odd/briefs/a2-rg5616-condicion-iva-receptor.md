# Brief A2 — S1: condición IVA del receptor en el CAE (RG 5616/2024) (T1)

Tarea: T1 de `odd/tasks/afrelay-migration.md`. Backend solo (dominio + API +
persistencia + migración). **El cliente SOAP (`wsaa.py`/`wsfe.py`) queda
intacto** — la migración de cliente es T3/T4.

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Spec S1 + Estado actual + Investigación
  §4 (comparación de payloads) + §7 riesgo 2.
- `docs/specs/p13_invoicing.md` → RNF-P13-09 (la escribió A1) + RNF-P13-06
  (integridad CAE, `ImpTotal` del pedido) + RNF-P13-05 (degradación, sin
  cambios aquí).
- Catálogo ARCA oficial (fuente: `FEParamGetCondicionIvaReceptor`, respuesta
  de homologación 2026-02-23, conservada en AFRelay
  `docs/response_examples/FEParamGetCondicionIvaReceptorResponse.xml`):
  `1` IVA Responsable Inscripto · `4` IVA Sujeto Exento · `5` **Consumidor
  Final** · `6` Responsable Monotributo · `7` Sujeto No Categorizado ·
  `8` Proveedor del Exterior · `9` Cliente del Exterior · `10` IVA Liberado
  Ley 19.640 · `13` Monotributista Social · `15` IVA No Alcanzado ·
  `16` Monotributo Trabajador Independiente Promovido.
- Decisión del usuario en `PREGUNTAS.md` (2026-12-04, D3): default `5` +
  presupuesto→5 (documentado; el user puede vetar antes del PR).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`. Baseline `origin/main` @ `0a20630`.
- Suite local: `cd backend && python -m pytest -q` (sqlite in-memory; sin
  Postgres en el LXC — decisión del user). Baseline a verificar antes de
  empezar (se asume verde en main).
- Código/tests en inglés; docstrings en español. Solo comentarios de valor:
  el porqué no obvio (regla del user, 2026-12-04); nunca justificación de
  workaround. Money: str (JSONResponse no serializa Decimal). No agregar
  dependencias.
- **No commitear ni pushar** — el orquestador lo hace.

## TDD: RED primero
Escribí los 10 tests en rojo ANTES del código (rojo por falta del campo/validación):

**`backend/tests/unit/domain/test_invoicing.py`** (extender, no reescribir):
1. `build_fe_cae_request` incluye `CondicionIVAReceptorId` = **5** cuando
   `Invoice.receptor_condicion_iva` no se setea (default).
2. `build_fe_cae_request` con `receptor_condicion_iva=6` → el dict de la línea
   tiene `CondicionIVAReceptorId: 6` (passthrough explícito).
3. `Invoice` (dataclass) acepta `receptor_condicion_iva=5` por default y
   persiste el valor (frozen dataclass, campo int).
4. `Invoice`/validación con `doc_tipo=99` (presupuesto, `doc_nro=0`) y
   `receptor_condicion_iva=6` → `InvoiceValidationError` (el presupuesto solo
   admite 5).
5. Valor fuera de catálogo (`receptor_condicion_iva=0` y `=99`) →
   `InvoiceValidationError`; valores de catálogo `{1,4,5,6,7,8,9,10,13,15,16}`
   → OK.

**`backend/tests/integration/api/test_invoices_api.py`** (extender; fixtures
existentes con `FakeAfipClient`):
6. `POST /invoices` sin `receptor_condicion_iva` → 201 y el dict pasado a
   `request_cae` (capturado por el fake) contiene
   `CondicionIVAReceptorId: 5` en cada línea de `FeDetReq`.
7. `POST /invoices` con `receptor_condicion_iva: 7` → el dict del fake tiene
   `7`.
8. `POST /invoices` con `receptor_condicion_iva: 0` → **422** (sin llamar al
   client).
9. `POST /invoices` con `doc_tipo: 99` + `receptor_condicion_iva: 7` → **422**
   (sin llamar al client).

**`backend/tests/integration/data/test_invoice_repository.py`** (extender):
10. Roundtrip: guardar `Invoice` con `receptor_condicion_iva=6` y releer →
    `6`; invoice sin el campo (default) → `5`.

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `backend/src/domain/invoicing.py` | REFACTOR LOCAL: catálogo `RECEPOR_CONDICIONES_ARCA = frozenset({1,4,5,6,7,8,9,10,13,15,16})`; `Invoice` gana `receptor_condicion_iva: int = 5`; validación (catálogo + presupuesto→5) junto a las validaciones existentes; `build_fe_cae_request` manda `CondicionIVAReceptorId` en cada línea de `FeDetReq` |
| `backend/src/api/v1/invoicing/schemas.py` | APPEND: `InvoiceCreate.receptor_condicion_iva: int = 5` (sin constraint en schema — la validación es del dominio, 422 vía `InvoiceValidationError` mapeado como hoy) |
| `backend/src/api/v1/invoicing/router.py` | REFACTOR LOCAL: passthrough del campo en el `Invoice` que construye (si el router hoy arma el dominio a mano) |
| `backend/src/domain/use_cases/issue_invoice.py` | REFACTOR LOCAL: propagar el campo pedido→dominio si no llega por `InvoiceCreate` (verificar cómo se arma el `Invoice` hoy; una sola vía, sin duplicar) |
| `backend/src/data/models.py` | APPEND: columna `receptor_condicion_iva: Mapped[int]` (`NOT NULL DEFAULT 5`) en `InvoiceORM` |
| `backend/src/data/repositories/sql_invoice_repository.py` | REFACTOR LOCAL: mapeo ORM↔dominio del campo (add + get) |
| `backend/migrations/0023_invoices_receptor_condicion_iva.sql` | NUEVO: `ALTER TABLE invoices ADD COLUMN receptor_condicion_iva INTEGER NOT NULL DEFAULT 5;` (estilo/comentarios-estructura de `0011_invoicing.sql`; las migraciones SQL están fuera del barrido de comentarios) |
| `backend/tests/unit/domain/test_invoicing.py` | EXTENDER (tests 1–5) |
| `backend/tests/integration/api/test_invoices_api.py` | EXTENDER (tests 6–9) |
| `backend/tests/integration/data/test_invoice_repository.py` | EXTENDER (test 10) |

## Reglas de negocio (testeables)
1. Default `5` en **dos** lugares coherentes: `Invoice` (dominio, autoridad) y
   `InvoiceCreate` (API, conveniencia) — el dominio valida siempre.
2. El campo viaja en **cada línea** de `FeDetReq` (la spec ARCA lo pide por
   comprobante; Toscana emite 1 línea de 1 registro — igual por línea).
3. `MonCotiz`: **invariante** — el dominio ya lo manda (`1`); el model
   AFRelay lo acepta (`float`) y el template lo renderiza.
4. El resto del payload de `build_fe_cae_request` es invariante byte a byte
   (los tests existentes de `build_fe_cae_request` @31/433/462/480 siguen
   verdes sin tocar).
5. Migración: solo ADD COLUMN con default (sin reescritura de datos; los
   comprobantes existentes son Factura C a CF → 5 es semánticamente correcto).

## Prohibiciones (safe mode)
1. **No tocar** `data/invoicing/wsaa.py`, `wsfe.py`, `ssl_session.py` ni sus
   tests (la migración de cliente es T3/T4/T6).
2. No tocar `pdfgenerator/`, `frontend/`, matriz RBAC ni
   `test_invoice_pdf_api.py`.
3. No agregar dependencias; no tocar `pyproject.toml`/`uv.lock`.
4. No agregar endpoints ni campos nuevos al contrato (el campo es uno solo:
   `receptor_condicion_iva`, opcional, default 5).
5. Solo comentarios de valor (regla del user, 2026-12-04).
6. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay/backend
python -m pytest -q tests/unit/domain/test_invoicing.py tests/integration/api/test_invoices_api.py tests/integration/data/test_invoice_repository.py
```
→ verde: baseline de esos archivos + los 10 tests nuevos, 0 failures. Luego:
`python -m pytest -q` (suite completa) → 0 regresiones.

## Output esperado
1. Archivos tocados + count de tests nuevos (debe ser 10).
2. Resultado literal del gate (ambos comandos).
3. Cómo quedó el passthrough (dónde se arma el `Invoice` con el campo).
4. Dudas/bloqueantes.
