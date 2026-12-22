# AFRelay — reemplazo del cliente ARCA propio (WSAA/WSFEv1 SOAP)

> **SUPERSEDED (capa de transporte)** — ODD `facturas-adoption`
> (`odd/tasks/facturas-adoption.md`): AFRelay fue reemplazado como capa de
> transporte ARCA por `arca-service/` (SDK `facturas` v0.30.0, PR #182). El
> trabajo de RG 5616 de este task (`receptor_condicion_iva` en dominio/DB)
> sigue vigente. Este archivo queda como registro histórico.

## Objetivo

Reemplazar el cliente ARCA propio del backend (SOAP zeep + firma CMS +
workaround SSL SECLEVEL) por **AFRelay** como única capa ARCA:

- AFRelay: https://github.com/NehuenLian/AFRelay — MIT, FastAPI. Referencia
  fijada: commit `f9869d8f7c5f61534f29ae8c63ddfc8a635eefd3` (2026-09-06).
- Corre como servicio aparte en `docker-compose` (raíz del repo).
- El backend deja de hablar SOAP: llama a AFRelay por HTTP con `httpx`
  (dependencia existente; no se agrega ninguna dependencia nueva).
- **Restricción dura: el contrato público no cambia** — `POST/GET /invoices`,
  `GET/PUT /invoicing/settings`, `GET /invoices/{id}/pdf`, matriz RBAC, PDF y
  frontend intactos. El cambio se limita a la capa `data/` (cliente), la config
  y la infraestructura.

- Baseline: `origin/main` @ `0a206304175c60b5d2a4913482be5b58e957aa41` (#84)
- Rama única para todo el trabajo: `feature/afrelay-migration` (desde main)
- Briefs: `odd/briefs/a1-…md` … `a8-…md` (uno por task, TDD, autocontenidos)

### Por qué (driver regulatorio — RG 5616/2024)

- Desde el **01/12/2026** ARCA rechaza las solicitudes de CAE que no incluyen
  `CondicionIVAReceptorId` (error **10246**; **10242** = valor no permitido;
  **10243** = valor inconsistente con la clase de comprobante). Fuente:
  RG 5616/2024 — múltiples fuentes independientes concuerdan en la fecha y en
  los códigos (dcisglobal.com, nimbodata.com, spomsolutions.com, README de
  arca-sdk); el manual oficial ARCA es la autoridad final (se confirma con el
  smoke de homologación, T5). **El plazo ya venció: hoy es 2026-12-04.**
- Estado actual: `build_fe_cae_request`
  (`backend/src/domain/invoicing.py:293-330`) **no lo manda**. El
  `condicion_iva` de settings es el del **emisor** (lo usa el PDF), no el del
  receptor. **Con el código actual Toscana no puede emitir.**
- AFRelay ya modela el campo (`FECAEDetRequest.condicion_iva_receptor`,
  `src/wsfev1/api/request_models/fecae_solicitar.py:81`, obligatorio en el
  template XML `soap_client/templates.py`) y expone
  `POST /wsfev1/FEParamGetCondicionIvaReceptor` (`wsfev1_endpoints.py:250`).
- Beneficio operativo: el backend deja de mantener WSAA (TRA + firma CMS
  PKCS#7), el workaround SSL SECLEVEL (claves DH débiles de ARCA,
  `ssl_session.py`) y el parseo zeep manual.

## Investigación (AFRelay @ f9869d8)

> Evidencia: clone de AFRelay @ `f9869d8` + `origin/main` @ `0a20630`. Todo
> file:línea verificado en Fase 1 (2026-12-04).

### 1. Endpoints a usar (request / response / error)

| Llamada actual | Endpoint AFRelay (ruta) | Request model | Response model |
|---|---|---|---|
| `WsaaClient` (TRA + loginCms + cache token/sign) | **Interno**: scheduler `afip_token_watchdog` + `POST /wsaa/loginCms` | — | — |
| `WsfeClient.last_authorized` | `POST /wsfev1/FECompUltimoAutorizado` (`wsfev1_endpoints.py:70`) | `{auth:{cuit:int}, pto_vta:int, cbte_tipo:int}` (aliases `Auth/PtoVta/CbteTipo`) | `FECompUltimoAutorizadoFullResponse` → `response.FECompUltimoAutorizadoResponse.FECompUltimoAutorizadoResult.{cbte_nro, errores, eventos}` |
| `WsfeClient.request_cae` | `POST /wsfev1/FECAESolicitar` (`wsfev1_endpoints.py:46`) | `{auth:{cuit}, fe_cae_req:{fe_cab_req:{cant_reg,pto_vta,cbte_tipo}, fe_det_req:[FECAEDetRequest]}}` | `FECAESolicitarFullResponse` → `...Result.{resultado, cbtes:[{cae, cae_fch_vto,…}], errores, eventos}` |
| (hoy: ninguna — gap de reconciliación) | `POST /wsfev1/FECompConsultar` (`wsfev1_endpoints.py:81`) | `{auth:{cuit}, fe_comp_cons_req:{pto_vta, cbte_tipo, cbte_nro}}` | `FECompConsultarFullResponse` → `...Result.{resultado, observaciones, cae,…}` |
| (no se usa en v1) | `POST /wsfev1/FEParamGetCondicionIvaReceptor` (`wsfev1_endpoints.py:250`) | `{auth:{cuit}}` | `FEParamGetCondicionIvaReceptorFullResponse` → `result_get.condicion_iva_receptor[]:{id, desc, cmp_clase}` (catálogo oficial en `docs/response_examples/FEParamGetCondicionIvaReceptorResponse.xml`, homologación 2026-02-23) |
| (healthcheck) | `GET /wsfev1/health/readiness` (`wsfev1_endpoints.py:38`) | — | NTP (`time.afip.gov.ar`) + `FEDummy` |

**Error model (todos los endpoints)**: `APIErrorResponseModel`
(`src/shared/api/response_models/errors.py`):
`{"status":"error","error":{"method":str,"error_type":str,"details":str}}`
(construido por `build_error_response`,
`src/shared/utils/response_management.py:11-20`).
`error_type ∈ {"HTTP Error","Network error","unknown"}`.

### 2. Auth del servicio

- Endpoints WSFEv1: `HTTPBearer` + `verify_token`
  (`src/shared/api/jwt_validator.py:10-15`): el Bearer se compara **directo**
  contra la env `JWT_SECRET_KEY` (default `"default-secret-change-me"`).
  **No es un JWT firmado**: es un secreto estático compartido. 401 si no
  coincide.
- `GET /docs`: Basic auth (`DOCS_USERNAME`/`DOCS_PASSWORD`,
  `src/shared/main.py`).
- Consecuencia para el backend: `Authorization: Bearer <AFRELAY_JWT_SECRET>` —
  no requiere firmar nada (D2). El default **no puede llegar a prod** (S3:
  compose lo fuerza con `${AFRELAY_JWT_SECRET:?}`).
- Verificado en f9869d8: compose upstream y código leen la **misma** env
  (`JWT_SECRET_KEY`) — no hay mismatch.

### 3. Ciclo del Ticket de Acceso (TA)

- **Scheduler**: APScheduler, job `afip_token_watchdog`, interval 11 h,
  `max_instances=1`, `coalesce=True`, run inmediato en el arranque
  (`src/wsaa/api/afip_token_scheduler.py:55-66`). El TA dura ~12 h (ARCA) →
  se renueva antes de expirar; NTP (`time.afip.gov.ar`) verifica la hora local
  antes de generar el TRA.
- **Workers**: el container corre `gunicorn -w 2` (Dockerfile:51). Coordinación
  entre workers: flag de archivo `src/wsaa/cache/initialized.flag`
  (`FileExistsError` = el otro worker ya lo corrió;
  `afip_token_scheduler.py:26-28,50-51`). TA expirado (o XML ausente) →
  regenerar.
- **Volúmenes** (compose upstream + `src/shared/paths_config/paths.py:18-29`):
  - `./host_certs → /app/src/shared/app_certs` (read-only):
    `returned_certificate.pem` + `PrivateKey.key` (certificado ARCA, fuera del
    repo).
  - `./host_xml → /app/src/shared/app_xml_files`:
    `loginTicketRequest.xml` + `loginTicketResponse.xml` (el TA sobrevive
    reinicios del container; solo se regenera si expiró).
- **homo/prod**: `IS_WSFE_PRODUCTION = False` / `IS_WSAA_PRODUCTION = False`
  **hardcodeados** en `src/{wsfev1,wsaa}/soap_client/url_manager.py:4` — no se
  eligen por env. URLs: WSFE homo `https://wswhomo.afip.gov.ar/wsfev1/service.asmx`,
  prod `https://servicios1.afip.gov.ar/wsfev1/service.asmx`; WSAA homo
  `https://wsaahomo.afip.gov.ar/ws/services/LoginCms`, prod
  `https://wsaa.afip.gov.ar/ws/services/LoginCms`. → D1: patch checked-in que
  habilita `AFRELAY_ENV` (homo|prod).
- **CUIT**: no entra al TRA (el template `loginTicketRequest.xml` solo lleva
  `timestamp` + `service="wsfe"`). El CUIT viaja **por request** en
  `Auth.Cuit` (`src/wsfev1/api/request_models/common.py`). El certificado
  montado debe corresponder al CUIT que factura. **Un solo CUIT alcanza para
  Toscana** (un CUIT; los paths son single-file, no por CUIT).
- **Readiness**: `GET /wsfev1/health/readiness` = NTP + `FEDummy`
  (llamada WSFE ligera con el TA).

### 4. Mapeo 1:1 (Toscana → AFRelay)

| Toscana hoy (`origin/main`) | AFRelay |
|---|---|
| `WsaaClient` (TRA + firma CMS + cache token/sign, `data/invoicing/wsaa.py`, 273 ln) | Interno de AFRelay (scheduler + flag). El backend **nunca** llama WSAA. |
| `WsfeClient.last_authorized(cuit, pv, tipo_cbte)` (`data/invoicing/wsfe.py`) | `POST /wsfev1/FECompUltimoAutorizado` → `cbte_nro` |
| `WsfeClient.request_cae(cuit, request)` (`data/invoicing/wsfe.py`) | `POST /wsfev1/FECAESolicitar` |
| (sin reconciliación: tras un timeout el número queda "perdido") | `POST /wsfev1/FECompConsultar` (nuevo, S2/S4) |
| `AfipClient` (async `asyncio.to_thread`, `data/invoicing/wsfe.py`) | `AfRelayClient` (httpx.AsyncClient, `data/invoicing/afrelay_client.py`) — mismo ABC (`last_authorized`, `request_cae`) + `consult` |
| `build_afip_client(config)` (fábrica zeep, `wsfe.py:210`) | `build_afip_client(config)` (fábrica httpx, T4) — la firma de la DI no cambia |
| `ssl_session.py` (SECLEVEL=1, DH_KEY_TOO_SMALL, 40 ln) | Desaparece (AFRelay lo maneja upstream) |

**Comparación de payloads**: `build_fe_cae_request`
(`domain/invoicing.py:293-330`) vs `FECAEDetRequest`
(`fecae_solicitar.py:56-88`):

| Campo | Toscana hoy | AFRelay |
|---|---|---|
| `Concepto, DocTipo, DocNro, CbteDesde/Hasta/Fch, ImpTotal, ImpTotConc, ImpNeto, ImpOpEx, ImpTrib, ImpIVA, FchServDesde/Hasta, FchVtoPago, MonId` | mandados | modelados (paridad exacta) |
| `MonCotiz` | se manda como `1` (invariante) | model `float \| None = 0.0`; el template lo renderiza (truthy) — el mismo valor viaja hoy por la vía SOAP |
| `CondicionIVAReceptorId` | **AUSENTE** | **requerido** — S1 lo agrega |
| `CbtesAsoc, Tributos, Iva, Opcionales, Compradores, PeriodoAsoc, Actividades` | no se usan | modelados (no se usan en v1: Factura C con `FchServ*` directos) |

→ El dict que arma el dominio (`FeCAEReq`) se consume **tal cual** por
`AfRelayClient` (passthrough + `Auth{Cuit}`); el único cambio de contenido es
el campo nuevo (S1).

**Contrato cross-servicio verificado (2026-12-04)**: el payload exacto de
`build_fe_cae_request` + `CondicionIVAReceptorId=5` parsea limpio contra los
models `FECAESolicitar` / `FECompUltimoAutorizado` / `FECompConsultar` del
pinned f9869d8 (pydantic 2.14.1 local vs 2.11.5 de AFRelay — el drift lo
cierra el smoke T5). `CondicionIVAReceptorId` es requerido en el model (sin
default): sin S1, AFRelay rechaza el payload con 422.

### 5. Mapeo de errores (AFRelay/ARCA → dominio)

| Qué pasa | Respuesta AFRelay | Excepción dominio | HTTP (router, invariante) |
|---|---|---|---|
| AFRelay inalcanzable (refused/timeout) | httpx `ConnectError`/`ReadTimeout` | `AfipUnavailableError` (tras 2 intentos) | 503 `afip_unavailable` |
| Secreto malo/ausente | 401 | `AfipCredentialMissingError` (sin retry) | 503 `afip_credential_missing` |
| Error interno de AFRelay | `{"status":"error","error":{…}}` | `AfipUnavailableError` (sin `details`) | 503 `afip_unavailable` |
| Error ARCA (`Errors.Err` con code/Msg) | FullResponse con `errors` | `AfipWsfeError` ("code: msg" saneado) | 400 con obs saneadas |
| Rechazo `R` + observaciones | `resultado="R"` | `AfipCaeResult(estado="R", observaciones)` → use case | 400 con obs |
| `A` sin CAE | — | `AfipWsfeError("respuesta ilegible")` | 400 |

Saneamiento (regla existente, `wsfe.py:15-16`, preservada): nada de
token/sign/paths en los mensajes. El campo `details` del error model **no se
propaga** (puede contener paths upstream).

### 6. Idempotencia y timeout (gap de reconciliación)

Hoy: el router chequea comprobante existente (`unique(order_id)`) antes de
emitir; `request_cae` usa el candidato (last_authorized + 1). Si la petición de
CAE **timeoutea con resultado desconocido**, un re-intento relé
`last_authorized` (si ARCA autorizó, el número ya avanzó) → no hay duplicado,
pero el comprobante se **pierde** (CAE en el servidor, sin PDF ni registro).

Diseño (S4): ante `AfipUnavailableError` de `FeCAESolicitar` con número
candidato conocido → `FECompConsultar(cuit, pv, tipo, nro)`:
- `resultado="A"` + CAE → persiste el comprobante y 201 (el CAE existió; el
  timeout fue en el camino de vuelta).
- `resultado="R"` + obs → 400 con obs saneadas.
- no encontrado / otro error → 503 (el número sigue disponible para el
  próximo intento).

### 7. Riesgos

1. **Upstream stale** (último commit 2026-09-06, maintainer único): mitigado
   por build fijado + patch checked-in + suite de contrato en el boundary
   (tests del client, T4) + smoke de homologación (T5). AFRelay es un boundary
   cerrado: si se quiebra, se forkea o se reemplaza — el contrato de Toscana
   no cambia.
2. **Render de `Iva`/`Tributo`/`Opcionales` vacías**: f9869d8 **es** el fix de
   esto (los últimos 3 commits de la referencia; los templates condicionan
   listas no vacías). Las facturas v1 (Factura C) mandan siempre
   `Iva=[]`/`Tributos=[]` → el smoke T5 **debe** incluir una Factura C (ese es
   exactamente el caso).
3. **Quirks upstream no usados en v1**: `<ar:Cuit>` duplicado en el template
   de `CbtesAsoc` (NC/ND) e iteración de `PeriodoAsoc` (`templates.py`). v1 no
   usa NC/ND/PeriodoAsoc — documentado, fuera de alcance.
4. **gunicorn -w 2 + TA en volumen**: OK (flag + NTP). En `recreate` del
   container el flag (dentro del container) se pierde → el scheduler corre en
   el arranque y solo regenera el TA si expiró (el TA vive en el volumen).
5. **Volúmenes `host_certs`/`host_xml`**: deben existir con contenido válido
   antes del primer uso WSFE; el servicio arranca y es healthy sin ellos
   (readiness reporta el fallo de WSFE), pero las emisiones fallan → 503
   `afip_unavailable` (la degradación ya existe, RNF-P13-05).

## Estado actual (P13 en origin/main @ 0a20630)

> Inventario completo en `odd/tasks/afip-invoicing.md` (T0–T7 DONE, mergeado
> 2026-11-22). Solo lo que toca esta migración:

| Archivo (evidencia) | Hoy | Cambia en |
|---|---|---|
| `backend/src/data/invoicing/wsaa.py` (273) | TRA + firma CMS + cache token | **T6 BORRAR** |
| `backend/src/data/invoicing/wsfe.py` (221) | `WsfeClient` + `AfipClient` (async) + fábrica zeep | **T6 BORRAR** (la fábrica se mueve a `afrelay_client.py` en T4) |
| `backend/src/data/invoicing/ssl_session.py` (40) | workaround SECLEVEL=1 | **T6 BORRAR** |
| `backend/src/data/invoicing/afrelay_client.py` | — | **T3/T4 NUEVO**: `AfRelayClient` (httpx) + `build_afip_client` |
| `backend/src/domain/invoicing.py` (460) | `build_fe_cae_request` **sin** `CondicionIVAReceptorId` (293-330); `Invoice` frozen; excepciones | **T1** (S1) + **T4** (protocolo `consult`) |
| `backend/src/api/v1/invoicing/schemas.py` | `InvoiceCreate` (`doc_tipo=99`, `receptor_nombre`) | **T1**: `receptor_condicion_iva` (default 5) |
| `backend/src/api/v1/invoicing/router.py` (359) | POST/GET /invoices, settings, degradación 503 | **T1**: passthrough del campo (el contrato solo crece) |
| `backend/src/domain/use_cases/issue_invoice.py` | read pedido → dominio → client → persist | **T1** (campo) + **T4** (reconciliación) |
| `backend/src/data/models.py` (`InvoiceORM:889`) | tabla `invoices` | **T1**: columna `receptor_condicion_iva` |
| `backend/src/data/repositories/sql_invoice_repository.py` (177) | mapeo ORM↔dominio | **T1**: mapeo del campo |
| `backend/migrations/0023_invoices_receptor_condicion_iva.sql` | — | **T1 NUEVO** |
| `backend/src/core/config.py` (bloques `AFIP_*`, `validate_startup`) | `afip_env`, paths de certs, overrides `AFIP_WSAA_URL`/`AFIP_WSFE_URL` | **T3**: `AFRELAY_URL`/`AFRELAY_JWT_SECRET` + validación prod; **retiro** de `AFIP_*` |
| `backend/.env.example` | `AFIP_ENV`, `AFIP_PRIVATE_KEY_PATH/CERT_PATH`, `AFIP_PRIVATE_KEY/CERT`, `AFIP_WSAA_URL/WSFE_URL` | **T3**: AFIP_* → AFRELAY_* |
| `backend/pyproject.toml` | `zeep>=4.3`, `cryptography>=43` | **T6**: retiro de ambos |
| `backend/src/api/v1/invoicing/dependencies.py` (39) | `get_afip_client` | **T4**: importa la nueva fábrica (firma de la DI invariante) |
| `backend/tests/unit/domain/test_invoicing.py` (507) | `build_fe_cae_request` @31/433/462/480 | **T1/T4** |
| `backend/tests/integration/api/test_invoices_api.py` (594) | `FakeAfipClient` (`last_authorized`, `request_cae`) | **T1/T4** (+`consult` en el fake) |
| `backend/tests/integration/api/test_invoicing_rbac_matrix.py` (262) | matriz RBAC | **INVARIANTE** (S6) |
| `backend/tests/integration/api/test_invoice_pdf_api.py` (264) | endpoint PDF | **INVARIANTE** |
| `backend/tests/integration/data/test_invoice_repository.py` (224) | repositorio | **T1** (roundtrip del campo) |
| `backend/tests/unit/data/test_afip_wsaa.py` (318) / `test_afip_wsfe.py` (272) | clients zeep con fakes | **T6 BORRAR** (los fakes no dependen de `core.config` — verificado) |
| `backend/tests/unit/domain/test_config_afip.py` (129) | validación AFIP_* | **T3**: reemplazado por `test_config_afrelay.py` |
| `pdfgenerator/` (`invoice_arca.py` + `tests/test_invoice_arca.py`) | render factura ARCA con QR | **INVARIANTE** |
| `frontend/src/modules/invoicing/` | acción facturar + AlertDialog | **INVARIANTE** (S6) |
| `docker-compose.yml` / `infra/` | **no existen en el repo** | **T2 NUEVOS** (db + afrelay) |
| `.gitignore` | cubre `.env`, `*.key`, `*.pem` | **T2**: `infra/afrelay/certs/*` + `infra/afrelay/xml/*` (`.gitkeep` quedan) |

## Specs

### S1 — Condición IVA del receptor en el payload de CAE (RG 5616/2024)

- `POST /invoices` acepta `receptor_condicion_iva` (int, **default 5** =
  Consumidor Final). Validación en el **dominio** (autoridad única): valor ∈
  catálogo ARCA oficial `{1, 4, 5, 6, 7, 8, 9, 10, 13, 15, 16}`
  (`FEParamGetCondicionIvaReceptor`, homologación 2026-02-23) →
  `InvoiceValidationError` (422) si no.
- **Presupuesto** (`doc_tipo=99`, `doc_nro=0`) exige
  `receptor_condicion_iva=5`; otro valor → 422.
- `Invoice` (dominio) persiste el valor; `build_fe_cae_request` manda
  `CondicionIVAReceptorId` en cada línea de `FeDetReq`.
- Migración `0023_invoices_receptor_condicion_iva.sql`:
  `ALTER TABLE invoices ADD COLUMN receptor_condicion_iva INTEGER NOT NULL
  DEFAULT 5` (los comprobantes existentes son Factura C a CF — default
  semánticamente correcto).
- El contrato público solo **crece** (campo opcional con default): el frontend
  existente sigue funcionando sin cambios.

### S2 — `AfRelayClient` como única capa ARCA

- `backend/src/data/invoicing/afrelay_client.py`: `AfRelayClient` sobre
  `httpx.AsyncClient` (`base_url` + `Authorization: Bearer <secret>`, timeout
  30 s, **retry ×2 solo en errores de red**: `ConnectError`/`ReadTimeout`).
- Métodos (mismo ABC que `AfipClient` actual): `last_authorized(cuit,
  punto_venta, tipo_cbte) -> int`; `request_cae(cuit, request: dict) ->
  AfipCaeResult`; `consult(cuit, punto_venta, tipo_cbte, numero) ->
  AfipConsultResult` (nuevo).
- El dict del dominio (salida de `build_fe_cae_request`) es **passthrough** en
  `fe_cae_req`; el client solo agrega `Auth{Cuit}`.
- Mapeo de errores (tabla §5). **Sin leakage**: token/secrets/paths jamás en
  mensajes de excepción; `details` del error model no se propaga.
- `build_afip_client(settings)` (fábrica, se mueve desde `wsfe.py` en T4): con
  `AFRELAY_URL` → `AfRelayClient`; sin config → client que lanza
  `AfipUnavailableError` al llamar (sin crash en el arranque; degradación 503
  invariante, RNF-P13-05).

### S3 — Infra: AFRelay en docker-compose

- `docker-compose.yml` en la raíz: servicios `db` (Postgres, migrado tal cual)
  + `afrelay` (build `infra/afrelay/`, imagen tagged `toscana/afrelay:f9869d8`),
  red propia `toscana`, **sin puertos públicos en afrelay** — solo
  `127.0.0.1:8110:8000` (el backend corre en el host; el puerto no se expone a
  la LAN).
- `infra/afrelay/Dockerfile`: multi-stage `python:3.11-slim`; fetch de AFRelay
  @ `f9869d8` (build-arg, inmutable); `git apply --check` + `git apply` del
  patch checked-in `0001-env-flag.patch` (D1); `pip install requirements`
  (pins upstream); `gunicorn -w 2 -k uvicorn.workers.UvicornWorker :8000`;
  `USER appuser`; `HEALTHCHECK /health/liveness`.
- Volúmenes: `./infra/afrelay/certs → /app/src/shared/app_certs:ro`,
  `./infra/afrelay/xml → /app/src/shared/app_xml_files` (gitignored,
  `.gitkeep`).
- Secrets: compose **fuerza** `${AFRELAY_JWT_SECRET:?…}` (falla el `up` si no
  existe — el default `default-secret-change-me` no puede llegar a prod);
  `AFRELAY_ENV` (default `homo`, prod explícito).
- `infra/afrelay/README.md`: carga de certificados (ARCA:
  `returned_certificate.pem` + `PrivateKey.key`), CUIT, homo vs prod.

### S4 — Reconciliación tras timeout (protocolo S2)

- En `issue_invoice` (use case): ante `AfipUnavailableError` de `request_cae`
  con número candidato conocido → `consult`: `resultado="A"` + CAE → persiste y
  201; `R` + obs → 400 con obs saneadas; no encontrado → 503 (el número sigue
  disponible).
- Contratos de API sin cambios (mismos códigos que hoy: 201/400/409/503).

### S5 — Ciclo de TA (interno de AFRelay, el backend no conoce)

- Documentado en Investigación §3: scheduler 11 h + flag + NTP; TA persistido
  en `host_xml`; certificado en `host_certs`. El backend no llama WSAA, no
  guarda token/sign y no expone credenciales ARCA (salen del backend del todo).

### S6 — Contrato público y UX invariantes

- Rutas, payloads (salvo el campo nuevo de S1), códigos, matriz RBAC
  (`test_invoicing_rbac_matrix.py` invariante), PDF (`pdfgenerator`), frontend
  y el AlertDialog de irreversibilidad (RNF-P13-01/05) no cambian.

### S7 — Retiro del SOAP propio

- Borran `wsaa.py`, `wsfe.py`, `ssl_session.py` + sus tests unitarios +
  `zeep>=4.3` y `cryptography>=43` de `pyproject.toml` (`uv.lock`
  regenerado). Cero referencias en `backend/src` y `backend/tests` (gates de
  grep, G4).

## Decisiones

- **D1 [ABIERTA — bloqueante Fase 2]** — homo/prod en AFRelay: upstream
  hardcodea `IS_WSFE/WSAA_PRODUCTION=False`. **Propuesta (default si no hay
  respuesta)**: build fijado @ f9869d8 + patch checked-in
  `infra/afrelay/0001-env-flag.patch` que convierte las constantes en
  `os.environ.get("AFRELAY_ENV", "homo") == "prod"`; sin fork (visible en el
  repo, auditable; el drift upstream no afecta la imagen ya construida).
  Alternativa: fork (rechazada: costo de mantenimiento sin beneficio ahora).
- **D2 [ABIERTA — bloqueante Fase 2]** — auth backend→AFRelay: secreto
  compartido `AFRELAY_JWT_SECRET` vía `Authorization: Bearer` (AFRelay compara
  directo, no firma). Compose fuerza el default. **Propuesta**: mantener el
  secreto compartido (servicio único interno en 127.0.0.1; un JWT firmado no
  agrega seguridad real y sí agrega dependencia al backend).
- **D3 [ABIERTA — default documentado]** — `receptor_condicion_iva`: **default
  5** (Consumidor Final) + catálogo `{1,4,5,6,7,8,9,10,13,15,16}` +
  presupuesto→5 (S1). La RG 5616/2024 ya está vigente (01/12/2026): **no
  conviene demorar T1** — se implementa con el default documentado; Gaspar
  puede vetar el default antes del PR.
- **D4 [ABIERTA — bloqueante Fase 2]** — dónde corre AFRelay:
  `docker-compose.yml` único en la raíz con `db` + `afrelay` (`docker compose
  up` = todo), afrelay sin puertos públicos (solo `127.0.0.1:8110`), un solo
  CUIT. Alternativa: `compose.afrelay.yml` separado (rechazada: dos archivos
  para el mismo entorno).
- **D5 [ABIERTA — no bloqueante]** — AFRelay corre en el mismo host que el
  backend (mini-PC) → `AFRELAY_URL=http://127.0.0.1:8110`. Si AFRelay se muda
  a otra máquina (p. ej. TrueNAS), cambia el env (y se revisa el binding del
  puerto de compose).

## Tasks

Rama única: `feature/afrelay-migration` (desde `origin/main` @ `0a20630`).
Convención: commit conventional por task (`feat(invoicing): …` /
`test(invoicing): …` / `docs(invoicing): …` / `chore(invoicing): …`), un
commit por task (los archivos compartidos se integran antes de commitear).
Brief por task en `odd/briefs/`.

### T0 — Docs (spec + log cruzado)
- Archivos: `docs/specs/p13_invoicing.md` (actualiza RNF-P13-02/03: sin
  `AFIP_*` en el backend, sin WSAA en el backend; AFRelay vía compose; agrega
  RNF-P13-09 condición IVA del receptor), `odd/tasks/afip-invoicing.md`
  (Log: migración a AFRelay con puntero a este task file).
- Precondición: ninguna.
- DoD: diff = solo esos 2 archivos; coherente con este file; sin cambios en el
  resto de la spec.
- Brief: `a1-docs-afrelay.md`.

### T1 — Dominio + S1 (condición IVA del receptor)
- Precondición: T0.
- Archivos: `domain/invoicing.py` (catálogo, `Invoice.receptor_condicion_iva`,
  validación, `build_fe_cae_request`), `api/v1/invoicing/{schemas,router}.py`
  (campo default 5), `domain/use_cases/issue_invoice.py` (passthrough),
  `data/models.py` (columna), `data/repositories/sql_invoice_repository.py`
  (mapeo), `migrations/0023_invoices_receptor_condicion_iva.sql`, tests
  (`unit/domain/test_invoicing.py`, `integration/api/test_invoices_api.py`,
  `integration/data/test_invoice_repository.py`).
- Reglas: S1 + los 10 tests del brief.
- DoD: G1 verde (baseline + 10 tests nuevos, 0 regresiones); `wsaa.py`/`wsfe.py`
  intactos.
- Brief: `a2-rg5616-condicion-iva-receptor.md`.

### T2 — Infra: AFRelay en compose
- Precondición: D1 + D4 aprobadas (o defaults documentadas).
- Archivos: `infra/afrelay/{Dockerfile,0001-env-flag.patch,README.md}`,
  `infra/afrelay/certs/.gitkeep`, `infra/afrelay/xml/.gitkeep`,
  `docker-compose.yml` (nuevo: db + afrelay), `.gitignore`.
- Reglas: S3 + gate del patch (`git apply --check` en el build).
- DoD: `docker compose build` OK (el patch aplica a f9869d8); `docker compose
  up -d afrelay` → healthy (liveness); `GET /wsfev1/health/readiness` 200; test
  de URL con `AFRELAY_ENV=prod` (docker exec) → endpoint de producción. Sin
  Docker en el entorno: DoD parcial + declaración en el PR (no bloquea T3+).
- Brief: `a3-infra-afrelay-compose.md`.

### T3 — AFRelayClient + config
- Precondición: T1.
- Archivos: `data/invoicing/afrelay_client.py` (nuevo: client, sin fábrica),
  `core/config.py` (agrega AFRELAY_* + validación prod; los campos `afip_*`
  **quedan** — la vía SOAP sigue viva hasta T4; se retiran en T6),
  `.env.example` (agrega AFRELAY_*; las líneas AFIP_* se retiran en T6),
  `tests/unit/data/test_afrelay_client.py` (nuevo, httpx.MockTransport, cero
  red), `tests/unit/domain/test_config_afrelay.py` (nuevo),
  `tests/unit/domain/test_config_afip.py` (borrar: su sujeto — validación prod
  AFIP_* — deja de existir en T3).
- Reglas: S2 (client + errores) + S3 (config). El cliente nativo y sus tests
  quedan **intactos** (los fakes no dependen de `core.config` — verificado).
- DoD: G2 verde (suite backend completa, incluidos
  `test_afip_wsaa.py`/`test_afip_wsfe.py` intactos).
- Brief: `a4-afrelay-client-config.md`.

### T4 — Wiring + reconciliación (S4)
- Precondición: T2, T3.
- Archivos: `data/invoicing/afrelay_client.py` (fábrica `build_afip_client` +
  `consult`), `api/v1/invoicing/dependencies.py` (importa la nueva fábrica),
  `domain/invoicing.py` (protocolo `consult` + `AfipConsultResult`),
  `domain/use_cases/issue_invoice.py` (flujo S4),
  `tests/integration/api/test_invoices_api.py` (+`consult` en el fake; 3 tests
  de reconciliación).
- Reglas: S4 + S2 (fábrica). Contrato público invariante.
- DoD: G3 verde (suite backend completa); `get_afip_client` sin referencia al
  cliente SOAP.
- Brief: `a5-wiring-reconciliacion.md`.

### T5 — Smoke en homologación (pendiente credenciales externas)
- Precondición: T4 + certificados cargados en `infra/afrelay/certs`.
- Flujo real contra AFRelay `AFRELAY_ENV=homo` + cert ARCA de homologación:
  `FECompUltimoAutorizado` → `FeCAESolicitar` Factura C (receptor 99 / cond 5 —
  el caso de `Iva=[]`/`Tributos=[]`) → CAE de 14 dígitos. Caso de
  reconciliación si es inducible; si no, se documenta el estado.
- DoD: resultado declarado en el PR (CAE obtenido / pendiente de
  credenciales) — mismo criterio que T8 de P13.
- Brief: `a6-smoke-homologacion.md`.

### T6 — Cleanup del SOAP propio
- Precondición: T4 (T5 si hay credenciales; si no, T5 se declara pendiente y T6
  sigue — el smoke no depende del código a borrar).
- Archivos: `data/invoicing/{wsaa,wsfe,ssl_session}.py` (borrar),
  `tests/unit/data/{test_afip_wsaa,test_afip_wsfe}.py` (borrar),
  `core/config.py` (retiro de los campos `afip_*` — quedaron inertes desde T3),
  `.env.example` (retiro de las líneas `AFIP_*`), `pyproject.toml` (zeep,
  cryptography) + `uv.lock` (regenerar).
- DoD: G4 verde + gates de grep vacíos (comandos exactos en el brief);
  `uv sync --frozen` OK.
- Brief: `a7-cleanup-soap.md`.

### T7 — Entrega
- Gates: suite backend completa (local + CI), suite pdfgenerator (invariante),
  PR `feature/afrelay-migration → main` con justificación por hunk y estado de
  T5.
- Resumen final (≤5 líneas): link PR, tests pasados/total, decisiones tomadas y
  pendientes, estado T5.
- Brief: `a8-entrega-pr.md`.

## Gates

- **G1** (T1): `cd backend && python -m pytest -q tests/unit/domain/test_invoicing.py tests/integration/api/test_invoices_api.py tests/integration/data/test_invoice_repository.py`
- **G2** (T3): suite backend completa: `cd backend && python -m pytest -q`
- **G3** (T4): G2 + los tests de reconciliación en `test_invoices_api.py`
- **G4** (T6): G3 + greps vacíos:
  `grep -rnE "zeep|WsaaClient|WsfeClient|ssl_session|create_afip_ssl_context" backend/src backend/tests`
  → vacío; `grep -n "zeep\|cryptography" backend/pyproject.toml` → vacío;
  `grep -rn "afip_env\|afip_private_key\|afip_cert_path\|afip_wsaa_url\|afip_wsfe_url" backend/src backend/tests`
  → vacío

## Status

- 2026-12-04: **Fase 1 (diseño) completa** — investigación con evidencia de
  ambos repos, briefs a1–a8, D1–D5 cargadas en `PREGUNTAS.md`.
- 2026-12-05: **Fase 2 completa (T0–T7)**: T0 ✅ `9be2b4d`, T1 ✅ `9e850d7`,
  T2 ✅ `8d64d91`, T3 ✅ `f952b99`, T4 ✅ `73f5a75`, T6 ✅ `4a0bfe0`,
  docs `bba989e`/`b038785`; T5 **runtime nativo verificado con dummies**
  (L11), smoke ARCA pendiente de cert+CUIT+ptoVta en manos del user;
  T7 ✅ **PR #92 abierto** (checklist de pre-PR completa: suite backend
  2016/4 = baseline, pdfgenerator 61, G4 greps vacíos, sin credenciales en
  infra). Baseline suite backend medida en HEAD limpio: 2038 passed /
  4 failed preexistentes
  (order_window por TZ UTC-3, whatsapp window) — barra de cada task: 0
  regresiones.
- Rama: `feature/afrelay-migration` (worktree
  `/root/projects/toscana-pastry-afrelay`), desde `origin/main` @ `0a20630`.

## Log

- **L1** (2026-12-04): pedido de Gaspar: reemplazar el cliente ARCA propio por
  AFRelay (f9869d8, docker-compose, httpx) en dos fases — (1) diseño sin tocar
  código (task file + briefs + PREGUNTAS), (2) ejecución delegada en
  subagentes. Driver: RG 5616/2024 (`CondicionIVAReceptorId` obligatoria desde
  2026-12-01; con el código actual Toscana no puede emitir).
- **L2** (2026-12-04): Fase 1 completa: investigación AFRelay @ f9869d8
  (endpoints, auth, TA, mapeo 1:1, errores, reconciliación, riesgos) + P13 @
  0a20630; 8 briefs; D1–D5 (D1/D2/D4 bloqueantes con propuesta; D3 default
  documentado; D5 no bloqueante).
- **L3** (2026-12-04): convención de nombres de rama (Gaspar, Git Flow): la
  rama se renombró de `feat/afrelay-migration` a `feature/afrelay-migration`.
- **L4** (2026-12-05): T0 completa (spec p13 coherente + log cruzado) —
  commit `9be2b4d`, verificado contra el brief a1 regla por regla.
- **L5** (2026-12-05): T1 completa — commit `9e850d7`: `receptor_condicion_iva`
  (default 5, catálogo RG 5616/2024) en dominio/API/persistencia,
  `CondicionIVAReceptorId` en el payload, migración 0023, 10 tests nuevos,
  G1 142 passed. Baseline real medida en HEAD limpio: 2038 passed / 4 failed
  preexistentes (order_window por TZ UTC-3 + whatsapp window; ninguno toca
  invoicing; en CI/UTC pasan).
- **L6** (2026-12-05): T2 completa — commit `8d64d91`: compose raíz con
  `afrelay` (127.0.0.1:8110, JWT obligatorio, certs/xml volúmenes),
  `0001-env-flag.patch` (AFRELAY_ENV, aplica limpio en f9869d8 verificado),
  Dockerfile multi-stage con fail-fast del patch, README. Gate estático:
  Docker ausente en el LXC — build/up quedan en CI/deploy.
- **L7** (2026-12-05): T3 completa — commit `f952b99`: `AfRelayClient` httpx
  (retry red, 401→credencial, error model→unavailable sin exponer details),
  config `AFRELAY_*` (prod exige ambas, degradación sin crash), 17 tests.
  Nota: el brief a4 describía la respuesta `request_cae` con `Cbtes` (shape
  WSDL); el contrato real AFRelay usa `FeDetResp.FECAEDetResponse[]` — el
  cliente parsea el shape real.
- **L8** (2026-12-05): T4 completa — commit `73f5a75`: wiring vivo
  (`get_afip_client` → `build_afip_client(AFRELAY)`), protocolo `consult`,
  reconciliación S4 (timeout → consult A persiste / R → 400 / N → 503).
  Fix de diseño: `AfipConsultResult.cae_vto` parseada de `FchVto` del
  `FECompConsultar` real — se descartó la síntesis `fecha+10d` (dato
  fabricado). 35/35 en invoices API, suite 2054/4 (0 regresiones).
- **L9** (2026-12-05): T5 **pendiente de credenciales** — requiere
  certificado ARCA de homologación (`returned_certificate.pem` +
  `PrivateKey.key`) en `infra/afrelay/certs/` (en manos del user) y un
  entorno con Docker (ausente en el LXC de Hermes). Sin certs no se emite
  nada: el smoke se declara pendiente, no se fuerza (regla del brief a6).
- **L10** (2026-12-05): T6 completa — borrado del SOAP propio
  (wsaa/wsfe/ssl_session + 3 test files, −38 tests), 7 campos `afip_*` de
  config fuera, `zeep`/`cryptography` fuera de pyproject, lock regenerado.
  Corrección de dep: `google-auth[requests]` (el extra existente) porque
  `requests` era transitivo de zeep y `domain/auth/google.py` lo importa a
  nivel de módulo — mismo paquete que ya estaba en el lock, no es dep
  nueva. Gate G4: 4 greps vacíos, `uv sync --frozen` OK, suite 2016/4
  (los 4 preexistentes).
- **L11** (2026-12-05): T5 **runtime nativo verificado con certs dummy**
  (scratch, sin Docker — venv uv 3.12 + parche AFRELAY_ENV=homo +
  self-signed dummy en `app_certs/`). Evidencia: arranque OK; NTP OK;
  `loginTicketRequest.xml` firmado con el dummy; `ERROR - Failed to
  generate access token` en el scheduler (reintenta; ARCA rechaza el cert
  dummy — punto exacto donde entra el cert real); readiness 200
  (`FEDummyResult` AppServer/DbServer/AuthServer OK = conectividad real a
  `wswhomo.afip.gov.ar` desde este LXC); JWT: 403 sin token, 401 con token
  inválido. Pendiente solo: cert ARCA real (2 archivos) + CUIT + ptoVta.
  Al recibirlos: reemplazar en `app_certs/`, relanzar, TA en el arranque.
- **L12** (2026-12-05): T7 ejecutada — checklist de pre-PR completa
  (git log one-per-task ✓; tree limpio, certs/xml solo `.gitkeep` ✓;
  suite backend 2016/4 = baseline ✓; pdfgenerator 61 passed ✓; G4 greps
  vacíos ✓; grep credenciales en infra/compose/.env.example vacío — el
  default upstream solo aparece como texto en README/compose ✓;
  diffstat 47 files revisado, todo dentro del scope de los briefs ✓).
  `feature/afrelay-migration` pushada; **PR #92 abierto contra main**
  (body a8: objetivo, motivación RG 5616, tabla D1–D5, justificación
  por hunk, tests, infra, riesgo/rollback). Sin merges ni cierres.
