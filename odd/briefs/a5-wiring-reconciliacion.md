# Brief A5 — wiring AFRelay + reconciliación tras timeout (T4)

Tarea: T4 de `odd/tasks/afrelay-migration.md`. La vía AFRelay se vuelve la vía
viva: `get_afip_client` devuelve `AfRelayClient`, el use case reconcilia tras
un timeout desconocido y el protocolo del dominio gana `consult`. **El código
SOAP no se borra todavía** (T6) — solo deja de usarse.

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Specs S2 (fábrica), S4 (reconciliación) +
  Investigación §5 (mapeo de errores) + §6 (idempotencia/timeout).
- `backend/src/api/v1/invoicing/dependencies.py` actual (39 líneas:
  `get_afip_client` → `build_afip_client(settings)` del client SOAP).
- `backend/src/domain/use_cases/issue_invoice.py` actual (flujo: read pedido →
  build dominio → `last_authorized` → candidato → `request_cae` → persist).
- `backend/src/domain/invoicing.py` (protocolo `AfipClient` actual;
  `AfipConsultResult` ya agregado por T3).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- Precondición: T3 hecha (afrelay_client.py existe con `last_authorized` /
  `request_cae` / `consult` + `test_afrelay_client.py` verde).
- Suite: `cd backend && python -m pytest -q`. Baseline (post-T3) verde antes
  de empezar.
- **No commitear ni pushar** — el orquestador lo hace. Solo comentarios de
  valor (regla del user, 2026-12-04). No agregar dependencias.

## TDD: RED primero
Extender `backend/tests/integration/api/test_invoices_api.py` (fixtures
existentes: `FakeAfipClient`, `override_get_afip_client`). El fake gana un
método `consult` (memoria: dict `nro → outcome`). Los 3 tests de
reconciliación:

1. **Timeout → consult A → 201**: `request_cae` lanza
   `AfipUnavailableError`; el fake de `consult` para el número candidato
   devuelve `AfipConsultResult(estado="A", cae="30000000000001",
   observaciones=[])` → la API responde **201**, el comprobante queda
   persistido con ese CAE (el CAE existía en el servidor; el timeout fue en
   el camino de vuelta).
2. **Timeout → consult N → 503**: `request_cae` lanza `AfipUnavailableError`;
   `consult` devuelve `estado="N"` → la API responde **503**
   (`afip_unavailable`), **no** persiste nada. (El número sigue disponible: el
   próximo POST reintenta con el mismo candidato.)
3. **Timeout → consult R → 400**: `request_cae` lanza `AfipUnavailableError`;
   `consult` devuelve `estado="R"` + `observaciones` → la API responde **400**
   con las obs saneadas (el ARCA la rechazó aunque el client no lo vio).

Los tests 1–3 verifican además que `consult` se llamó **una sola vez** con el
número candidato exacto (last_authorized + 1).

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `backend/src/data/invoicing/afrelay_client.py` | REFACTOR LOCAL: agrega `build_afip_client(settings) -> AfipClient` — con `settings.afrelay_url` y `settings.afrelay_jwt_secret` → `AfRelayClient(…)`; sin config → client que lanza `AfipUnavailableError` al primer método (degradación sin crash — RNF-P13-05). El import de la vieja fábrica SOAP **no** se toca (sigue existiendo en `wsfe.py` hasta T6) |
| `backend/src/api/v1/invoicing/dependencies.py` | REFACTOR LOCAL: `get_afip_client` importa `build_afip_client` desde `afrelay_client` (no desde `wsfe`) |
| `backend/src/domain/invoicing.py` | REFACTOR LOCAL: el protocolo `AfipClient` gana `consult(cuit, punto_venta, tipo_cbte, numero) -> AfipConsultResult` (documentado como opcional-para-implementadores-antiguos: el fake de los tests vieros puede no implementarlo — verificar que ningún otro implementador rompa; si el protocolo es un ABC con método abstracto, evaluar `@abstractmethod` vs método base que lanza `NotImplementedError` según cómo lo resuelvan los tests existentes) |
| `backend/src/domain/use_cases/issue_invoice.py` | REFACTOR LOCAL: el flujo S4 (ver reglas) |
| `backend/tests/integration/api/test_invoices_api.py` | EXTENDER: `consult` en el fake + tests 1–3 |

### Flujo S4 en `issue_invoice` (exacto)
1. Hoy: `nro = last_authorized(...) + 1` → `request_cae(cuit, payload)`.
2. Nuevo: envolver `request_cae`:
   - éxito (A/R/C) → camino actual invariante.
   - `AfipUnavailableError` **con número candidato conocido** →
     `consult(cuit, pv, tipo, nro)`:
     - `estado="A"` + `cae` → construir el resultado como si el CAE hubiera
       vuelto (persist + 201), con las obs de consult si las hay.
     - `estado="R"` → 400 con obs saneadas (mismo tratamiento que un rechazo
       directo).
     - `estado="N"` u otro → propagar `AfipUnavailableError` (503).
   - `AfipCredentialMissingError` → propagar sin consult (503
     `afip_credential_missing`).
3. El resto del use case (validaciones, persistencia, códigos) es invariante.

## Reglas (testeables)
1. `get_afip_client` **no** importa nada de `wsfe.py`/`wsaa.py` después del
   cambio (`grep -n "invoicing.wsfe\|invoicing.wsaa" dependencies.py` → vacío).
2. El contrato público es invariante: mismos códigos (201/400/409/503), misma
   forma de errores (`afip_unavailable` / `afip_credential_missing` / obs).
3. Sin config AFRELAY: `get_afip_client` no explota (devuelve el client
   degradado); `POST /invoices` → 503 (test existente de degradación debe
   seguir verde — si usa `override_get_afip_client` con fake, agregar 1 caso
   con la fábrica real sin config si no existe).
4. `consult` solo se llama desde el use case (no desde el router); una sola
   vez por intento fallido.
5. La vía SOAP sigue importable (`wsfe.py` intacto) — T6 la borra.

## Prohibiciones (safe mode)
1. No borrar `wsaa.py`/`wsfe.py`/`ssl_session.py` ni sus tests (T6).
2. No tocar `schemas.py`/`router.py` salvo que el flujo S4 lo exija en el
   router (el 503 ya existe — no duplicar handlers).
3. No tocar `infra/`, `docker-compose.yml`, `pyproject.toml`, `pdfgenerator/`,
   `frontend/`.
4. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay/backend
python -m pytest -q tests/integration/api/test_invoices_api.py
python -m pytest -q
```
→ verde: baseline + 3 tests de reconciliación; suite completa sin regresiones
(incluidos `test_invoicing_rbac_matrix.py` y `test_invoice_pdf_api.py`
intactos).

## Output esperado
1. Archivos tocados.
2. Resultado literal de ambos comandos del gate.
3. Confirmación grep (punto 1 de reglas).
4. Cómo quedó el protocolo `consult` (abstractmethod vs base) y por qué.
5. Dudas/bloqueantes.
