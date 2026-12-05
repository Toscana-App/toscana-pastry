# Brief A4 — AFRelayClient (httpx) + config (T3)

Tarea: T3 de `odd/tasks/afrelay-migration.md`. Nueva capa de datos
`AfRelayClient` (httpx) + config `AFRELAY_*`. **El cliente SOAP y `get_afip_client`
siguen vivos e intactos** — el wiring es T4; el retiro del SOAP es T6.

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Specs S2/S3 + Investigación §1
  (request/response models con aliases), §2 (auth), §5 (mapeo de errores).
- Contratos AFRelay (referencia, no se modifica): `wsfev1_endpoints.py`
  (rutas), `fecae_solicitar.py`, `fe_comp_ultimo_autorizado.py`,
  `fe_comp_consultar.py` (models con aliases `Auth/PtoVta/CbteTipo/…`),
  `errors.py` + `response_management.py` (error model), `jwt_validator.py`.
- `backend/src/domain/invoicing.py` actual (excepciones, `AfipCaeResult`,
  `normalize_cae`, `parse_arca_fecha` — reutilizar, no reimplementar).
- `backend/src/core/config.py` actual (bloques `AFIP_*`, `validate_startup`).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- Suite: `cd backend && python -m pytest -q` (sqlite in-memory). Baseline
  verde antes de empezar.
- **No commitear ni pushar** — el orquestador lo hace.
- Solo comentarios de valor (regla del user, 2026-12-04). Cero dependencias
  nuevas (`httpx` ya está, >=0.27).

## TDD: RED primero
Escribí los tests en rojo primero.

**`backend/tests/unit/data/test_afrelay_client.py`** (NUEVO — `httpx.MockTransport`,
cero red; helper para construir `AfRelayClient` con transport inyectado y
`retry_backoff=0`):
1. `last_authorized(20405048516, 1, 11)` con 200
   `{"status":"success","response":{"FECompUltimoAutorizadoResponse":{"FECompUltimoAutorizadoResult":{"CbteNro":42}}}}`
   → devuelve `42`; el request enviado es exactamente
   `{"Auth":{"Cuit":20405048516},"PtoVta":1,"CbteTipo":11}` (claves alias, como
   modela AFRelay) y el header es `Authorization: Bearer <secret>`.
2. `last_authorized`: respuesta success con `Errors` (error ARCA en el
   FullResponse) → `AfipWsfeError`; el mensaje contiene code+msg del error y
   **nunca** el secret ni "Bearer".
3. `request_cae` success: body con `Resultado:"A"`, `Cbtes:[{"CAE":"<14 dígitos>","CAEFchVto":"2026-12-31"}]`,
   `CbteNro:7` → `AfipCaeResult(estado="A", cae="<14>", cbte_nro=7,
   fecha_vencimiento=parseada, observaciones=[])` (normalización con los
   helpers del dominio).
4. `request_cae` rechazo: `Resultado:"R"` + `Observaciones` →
   `AfipCaeResult(estado="R", observaciones=[…])` (sin excepción).
5. `request_cae` con `Resultado:"A"` pero sin `Cbtes`/`CAE` → `AfipWsfeError`
   (respuesta ilegible — misma regla que hoy).
6. `consult(cuit, pv, tipo, nro)` success `Resultado:"A"` + CAE →
   `AfipConsultResult(estado="A", cae=…)`; el body enviado es exactamente
   `{"Auth":{"Cuit":…},"FeCompConsReq":{"PtoVta":…,"CbteTipo":…,"CbteNro":…}}`.
7. `consult` "comprobante inexistente": AFRelay responde error model
   `{"status":"error","error":{"error_type":"HTTP Error","details":"…10167…"}}`
   → `AfipConsultResult(estado="N")` (no encontrado — el use case decidirá en
   T4).
8. `401` → `AfipCredentialMissingError` y **sin retry** (el transport vio 1
   sola llamada).
9. Error model (5xx de AFRelay o `status:"error"`) → `AfipUnavailableError`;
   el mensaje **no** contiene el valor de `details`.
10. `httpx.ConnectError` en los intentos 1 y 2, éxitos en el 3 → devuelve el
    resultado; el transport vio 3 llamadas (retry ×2, solo en errores de red).
11. `ConnectError` siempre → `AfipUnavailableError` tras 3 intentos.
12. `httpx.ReadTimeout` siempre → `AfipUnavailableError` tras 3 intentos.

**`backend/tests/unit/domain/test_config_afrelay.py`** (NUEVO — mismo patrón
de assertions que `test_config_afip.py` antes de borrarlo; leerlo primero para
reutilizar el patrón de failure de `validate_startup`):
13. Defaults: `afrelay_url is None` y `afrelay_jwt_secret is None` (modo
    degradado: sin config no hay crash en el arranque).
14. `ENVIRONMENT=prod` + `afrelay_url` + `afrelay_jwt_secret` →
    `validate_startup` OK.
15. `ENVIRONMENT=prod` + sin `afrelay_url` → `validate_startup` falla
    (mismo tipo de error que el pattern existente).
16. `ENVIRONMENT=prod` + sin `afrelay_jwt_secret` → falla.
17. `ENVIRONMENT=homo` (default) sin config AFRELAY → OK (degradación 503 al
    llamar, no al arrancar — RNF-P13-05).

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `backend/src/data/invoicing/afrelay_client.py` | NUEVO: `AfRelayClient` (ver diseño abajo) + `AFRELAY_TIMEOUT_SECONDS = 30.0` |
| `backend/src/domain/invoicing.py` | APPEND: dataclass frozen `AfipConsultResult` (`estado: str` ∈ {"A","R","N","E"}, `cae: str | None`, `observaciones: list[str]`) — solo el tipo; el protocolo `consult` llega en T4 |
| `backend/src/core/config.py` | REFACTOR LOCAL: agregar `afrelay_url: str \| None = None`, `afrelay_jwt_secret: str \| None = None`; `validate_startup`: en prod exige ambas (reemplaza el requisito de credenciales ARCA locales) — los campos `afip_*` **quedan** (los sigue leyendo la vía SOAP viva hasta T4; se retiran en T6) |
| `backend/.env.example` | APPEND: `AFRELAY_URL=http://127.0.0.1:8110` y `AFRELAY_JWT_SECRET=` (vacío; las líneas `AFIP_*` se retiran en T6) |
| `backend/tests/unit/data/test_afrelay_client.py` | NUEVO (tests 1–12) |
| `backend/tests/unit/domain/test_config_afrelay.py` | NUEVO (tests 13–17) |
| `backend/tests/unit/domain/test_config_afip.py` | BORRAR (su sujeto — validación prod AFIP_* — deja de existir en T3; las assertions sobrevivientes se portan al test nuevo si testean algo que siga vigente) |

### Diseño `AfRelayClient` (referencia para el implementador)
- `__init__(base_url: str, secret: str, timeout: float = AFRELAY_TIMEOUT_SECONDS,
  max_retries: int = 2, retry_backoff: float = 0.5, transport: httpx.AsyncBaseTransport | None = None)`
  — `transport` inyectable para MockTransport; el resto del test no toca la red.
- `async last_authorized(cuit, punto_venta, tipo_cbte) -> int` →
  `POST {base}/wsfev1/FECompUltimoAutorizado`.
- `async request_cae(cuit, request: dict) -> AfipCaeResult` →
  `POST {base}/wsfev1/FECAESolicitar` con body
  `{"Auth": {"Cuit": cuit}, "FeCAEReq": request}` (el dict del dominio es
  passthrough — claves `FeCabReq`/`FeDetReq` ya con aliases).
- `async consult(cuit, punto_venta, tipo_cbte, numero) -> AfipConsultResult` →
  `POST {base}/wsfev1/FECompConsultar` (ver test 6).
- Mapeo de estado (exacto, Investigación §5):
  - `httpx.ConnectError`/`ReadTimeout` → retry ×`max_retries` (backoff fijo) →
    persiste → `AfipUnavailableError("afrelay unavailable")`.
  - HTTP 401 → `AfipCredentialMissingError` (sin retry).
  - body `{"status":"error",…}` → `AfipUnavailableError` (mensaje sin `details`).
  - body `{"status":"success","response":…}` → navegar el FullResponse con
    claves alias; `Errors`/`Observaciones` del ARCA se convierten en
    `AfipWsfeError` (last_authorized) o `observaciones` (request_cae/consult).
- `AfipCaeResult`: reutilizar el existente del dominio (estado/cae/cbte_nro/
  fecha_vencimiento/observaciones); CAE con `normalize_cae`; fecha con
  `parse_arca_fecha`. `cbte_nro` del `CbteNro` del result (si está).
- **Saneamiento** (regla RNF-P13-05, preservar): ninguna excepción expone
  secret, paths ni `details` de AFRelay.
- El `httpx.AsyncClient` se crea por client (un solo instance) con
  `timeout=httpx.Timeout(timeout)`.

## Reglas (testeables)
1. El client **no conoce** SOAP/WSAA/zeep: import solo `httpx` + dominio
   (excepciones/types/helpers). `grep -n "zeep\|wsaa\|wsfe\|ssl" afrelay_client.py`
   → sin coincidencias en imports (las rutas `/wsfev1/…` son strings de URL,
   están permitidas).
2. El dict de request del dominio se pasa **sin transformación** (el test 1
   verifica la forma exacta del JSON).
3. `core.config`: los campos `afip_*` siguen presentes (T6 los retira); la
   validación prod ya no los menciona.
4. Sin factory en este task: `afrelay_client.py` no define `build_afip_client`
   (llega en T4) — `grep -c "def build_afip_client" afrelay_client.py` → 0.
5. `test_config_afip.py` borrado; ningún otro test lo importa.

## Prohibiciones (safe mode)
1. **No tocar** `data/invoicing/{wsaa,wsfe,ssl_session}.py` ni sus tests, ni
   `api/v1/invoicing/dependencies.py` (el wiring es T4).
2. No tocar el router, schemas, use case, repositorio, migraciones ni
   `pdfgenerator/`/`frontend/`.
3. No modificar `docker-compose.yml`/`infra/` (T2 los trae).
4. No agregar dependencias.
5. Solo comentarios de valor (regla del user, 2026-12-04).
6. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay/backend
python -m pytest -q tests/unit/data/test_afrelay_client.py tests/unit/domain/test_config_afrelay.py
python -m pytest -q
```
→ verde: los 17 tests nuevos + suite completa (los tests del cliente nativo
siguen pasando; los de config AFIP ya no existen).

## Output esperado
1. Archivos tocados + count de tests nuevos (debe ser 17).
2. Resultado literal de ambos comandos del gate.
3. Confirmación del punto 5 (grep) y de que `afip_*` sigue en config.
4. Dudas/bloqueantes.
