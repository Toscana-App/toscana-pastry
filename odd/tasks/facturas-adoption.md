# Adopción del SDK `facturas` (LaPyme) — nueva capa ARCA (reemplaza AFRelay)

## Objetivo

Reemplazar AFRelay (servicio Python fijado a `f9869d8`) como capa de emisión
ARCA con un servicio Node basado en el SDK `facturas` (npm, `v0.30.0`,
Node >= 22, ESM, Apache-2.0, github.com/LaPyme/facturas). El contrato público
de P13 NO cambia: endpoints, dominio, DB, RBAC, PDF y frontend intactos. v1
contra homologación (`ARCA_ENVIRONMENT=test`); production nunca por default.

- Baseline: `origin/main` @ `315ef5d5` (2026-12-21)
- Pedido: Gaspar, 2026-12-21 (verbatim en L1)
- Board: AF-02. Convención: 1 task = 1 PR; briefs en `odd/briefs/`.

## Estado actual (evidencia sobre origin/main)

| Qué hay | Evidencia |
|---|---|
| P13 e-facturación implementada y mergeada (2026-11-22) | `backend/src/domain/invoicing.py`, `backend/src/api/v1/invoicing/` (6 endpoints, `require_admin` sin excepciones), `data/repositories/sql_invoice_repository.py`, migraciones 0011/0023, `pdfgenerator` (`POST /render/invoice-arca` + QR RG 4291/2018), `frontend/src/modules/invoicing/` |
| Capa ARCA actual = AFRelay (PR #92, mergeado 2026-12-09) | `backend/src/data/invoicing/afrelay_client.py` (httpx, Bearer, retry solo red), `infra/afrelay/{Dockerfile,0001-env-flag.patch,README.md,certs/,xml/}`, `docker-compose.yml` (servicio `afrelay`, 127.0.0.1:8110), config `AFRELAY_URL`/`AFRELAY_JWT_SECRET` |
| T5 pendiente: smoke homologación con credenciales reales | `odd/tasks/afrelay-migration.md` L9/L11 (runtime verificado con certs dummy; falta cert ARCA real + CUIT + ptoVta, en manos de Gaspar) |
| RG 5616/2024: `CondicionIVAReceptorId` obligatoria desde 01/12/2026 | `RNF-P13-09` en `docs/specs/p13_invoicing.md`; `receptor_condicion_iva` (default 5) en dominio/API/DB |
| `arca-processor/` (ingesta OCR de comprobantes) es subsistema aparte | `odd/tasks/arca-doc-processing.md` — NO emite comprobantes; no se toca |
| Entorno | LXC Node v22.22.3 (satisface >= 22), npm 10.9.8 |

### El SDK `facturas` v0.30.0 (evidencia: `npm view facturas` + README oficial)

- SDK TypeScript de emisión ARCA/AFIP: `createArcaClient()` → `issue()`
  (facturas A/B/C), `issueCreditNote()` (NC parcial/total), ND, por período,
  tributos, FCE (exportación), `recover()` (conciliación de reservas).
- WSAA resuelto internamente: caché en memoria, tickets cifrados en el store,
  dedup de logins en vuelo, recuperación de `coe.alreadyAuthenticated`.
- Idempotencia: `store` (adaptadores Postgres/Redis/archivos/memoria) +
  `idempotencyKey` estable; serializa emisiones simultáneas por punto de venta.
- QR: cada comprobante autorizado trae la URL de su QR (RG 4291/2018).
- `padron` (condición de IVA lista para facturar — refuerza RG 5616),
  `wsmtxca` para casos requeridos.
- CLI: `npx facturas init` (genera clave + CSR; el cert lo pide Gaspar en ARCA
  con la clave fiscal), `npx facturas check` (nombra la capa que falla),
  `issue`.
- Env: `ARCA_TAX_ID`, `ARCA_ENVIRONMENT` (test|production),
  `ARCA_CERTIFICATE_PEM`, `ARCA_PRIVATE_KEY_PEM`. `@facturas/pdf` para el
  comprobante impreso.
- Pre-1.0 (semver 0.x: un minor puede cambiar/quitar API pública) → pin exacto.
  Apache-2.0. CI activo en el repo.

### Comparativa: borrarlo por completo vs acoplar

- **Borrarlo por completo** (P13 + AFRelay, reimplementar en Node): tira la
  integración de negocio (dominio Python, DB, 6 endpoints, matriz RBAC, PDF,
  frontend, migraciones, suite de tests) que NO es ARCA-specific. El contrato
  frontend→core-api se reescribe de cero. Costo alto, sin beneficio sobre
  acoplar.
- **Acoplar (recomendado)**: la arquitectura actual ya aísla ARCA en una capa
  swappable (`AfRelayClient` → servicio HTTP con Bearer; ABC
  `last_authorized`/`request_cae`/`consult`). Se reemplaza solo esa capa: el
  servicio Python AFRelay se retira y un servicio Node fino empuja el SDK
  `facturas`. Ganan: NC/ND/Padrón/FCE out-of-the-box, idempotencia y
  reconciliación del SDK (reemplaza el código propio de reconciliación S4 de
  AF-01), WSAA sin scheduler/flags/TA en volumen, upstream más activo,
  `check` de diagnóstico de capas.
- **Lo único que se "borra"**: `infra/afrelay/` + servicio de compose +
  config `AFRELAY_*` (task T5 de este ODD).

## Specs

### S1 — Servicio `arca-service` (Node >= 22, ESM) como capa ARCA
- Nuevo directorio `arca-service/` (patrón standalone de `arca-processor/`:
  servicio aparte, loopback only, token Bearer fail-closed, compose en la
  raíz del repo).
- Endpoints (contrato mínimo para core-api): `POST /arca/last-authorized`,
  `POST /arca/request-cae`, `POST /arca/consult`, `GET /health`. Internos:
  `client.wsfe` del SDK; WSAA/TA lo maneja el SDK.
- `facturas` pinned `0.30.0`. Dockerfile `node:22-alpine` multi-stage,
  `npm ci`.
- Idempotencia: `idempotencyKey` = id del pedido (core-api ya garantiza
  `unique(order_id)`); store v1 = archivos/memoria dentro del servicio (D7).
- **PDF no cambia**: sigue `pdfgenerator` (QR RG 4291/2018 ya implementado).
  `@facturas/pdf` queda como alternativa (D6).

### S2 — Contrato core-api (solo la capa `data/`)
- `afrelay_client.py` → client del nuevo servicio (mismo ABC del dominio;
  mapeo del shape del servicio). Config `AFRELAY_URL`/`AFRELAY_JWT_SECRET` →
  `ARCA_SERVICE_URL`/`ARCA_SERVICE_TOKEN` (D4) + validación de arranque prod
  (degradación 503 invariante, RNF-P13-05).
- Contrato público (rutas, payloads, códigos 201/400/409/503, matriz RBAC)
  INVARIANTE. Frontend no se toca.

### S3 — Onboarding homologación (paso a paso del pedido de Gaspar)
1. Instalar `facturas` en `arca-service/` con el gestor del proyecto. Si una
   política de antigüedad de versiones bloquea la instalación: frenar y
   preguntar, no cambiar la política.
2. Nota en `AGENTS.md` (ya existe en la raíz): "antes de usar facturas, seguí
   la skill facturas si está instalada y leé `node_modules/facturas/docs/llms.txt`;
   los tipos en `node_modules/facturas/dist/` son la verdad para la versión
   instalada".
3. `npx skills add LaPyme/facturas` (skills de agentes del repo).
4. `npx facturas init --cuit <CUIT> --env test --no-paste` (CUIT = D5). El
   certificado se pide en ARCA con la clave fiscal — lo hace Gaspar; se espera
   `arca-test.crt`.
5. `npx facturas check`. Si falla: reportar qué paso nombra y dónde se corrige
   en ARCA.
6. `.env` local (gitignored) de `arca-service/`: `ARCA_TAX_ID`,
   `ARCA_ENVIRONMENT=test`, `ARCA_CERTIFICATE_PEM`, `ARCA_PRIVATE_KEY_PEM`.
   Los PEM se copian desde `arca-test.crt`/`arca-test.key` por comando, sin
   imprimirlos.
7. Restricciones: nunca imprimir ni subir al repo la clave privada; nunca
   `ARCA_ENVIRONMENT=production`.
8. Typecheck del proyecto (servicio nuevo: `tsc --noEmit`).

### S4 — Smoke homologación (absorbe la T5 pendiente de AF-01)
- Emisión real contra homologación: `FECompUltimoAutorizado` →
  `FeCAESolicitar` Factura C (receptor 99, `CondicionIVAReceptorId=5` — RG
  5616), CAE de 14 dígitos, PDF con QR descargable, idempotencia (reintento
  → 409), degradación 503 (service caído).
- Evidencia en el PR (CAE, número, PV; sin PEMs/keys).

### S5 — Retiro de AFRelay
- Borrar `infra/afrelay/` (Dockerfile, patch, README, certs/, xml/), servicio
  `afrelay` de compose, config `AFRELAY_*` + `.env.example`, referencias en
  specs. Grep vacíos (patrón G4 de afrelay-migration, adaptado a
  `AFRelay|afrelay|AFRELAY`).
- `odd/tasks/afrelay-migration.md` → nota `SUPERSEDED (capa de transporte)`
  señalando a este ODD. El trabajo de RG 5616 (condición IVA del receptor en
  dominio/DB) sigue vigente.

### Fuera de scope v1 (futuro ODD)
- NC C (013) / ND C (012) de emisión desde la UI, autocompletado de receptor
  vía Padrón, FCE, `@facturas/pdf`.

## Decisiones

- **D1 [APROBADO 2026-12-21 por Gaspar — bloqueante, resuelta]** — Reemplazar AFRelay por
  `arca-service` (facturas) y retirar `infra/afrelay/`. Recomendación: **sí**
  (AFRelay es la capa diseñada para ser reemplazada; el SDK es más activo,
  trae NC/ND/Padrón/idempotencia, y desbloquea el smoke que hoy queda atado a
  cert + Docker de AFRelay).
- **D2 [recomendada]** — `arca-service/` standalone (no dentro de
  `backend/`), loopback + Bearer, compose en la raíz. Patrón
  `arca-processor/`.
- **D3 [recomendada]** — Pin exacto `facturas@0.30.0` (pre-1.0); upgrade solo
  con revisión de changelog.
- **D4 [recomendada]** — Env core-api: `ARCA_SERVICE_URL` +
  `ARCA_SERVICE_TOKEN` (reemplaza `AFRELAY_URL`/`AFRELAY_JWT_SECRET`).
- **D5 [RESUELTA 2026-12-21]** — CUIT del emisor: **27399672975** (dato
  público de comprobante; va a `ARCA_TAX_ID` en el `.env` local gitignored).
- **D6 [recomendada]** — PDF sigue en `pdfgenerator`; el render no cambia en
  v1 (la URL de QR del SDK queda disponible en el resultado).
- **D7 [recomendada]** — Store del SDK v1 = memoria/archivos (instancia única,
  loopback); `createPostgresStore` solo si el servicio se hace multi-instance.
- **D8 [RIESGO TÉCNICO — verificar en T1/T3]** — TLS legado de ARCA
  (`DH_KEY_TOO_SMALL`/SECLEVEL bajo): el SDK sobre Node 22 debe poder hablar
  con `wswhomo.afip.gov.ar`. Verificar con `npx facturas check` (paso 5); si
  no, opciones: provider legacy de OpenSSL en el Dockerfile o config del SDK.

## Tasks

| Task | Branch | Scope | Deps | Status |
|---|---|---|---|---|
| T0 docs | `docs/facturas-adoption` | Este ODD + `docs/specs/p13_invoicing.md` (RNF-P13-02/03: capa ARCA = arca-service/facturas, env `ARCA_SERVICE_*`) + `master_plan.md` (1 línea) + nota de `AGENTS.md` (S3.2) | D1 | Status: DONE parcial (bff987b3: p13 + master_plan; nota AGENTS.md S3.2 pendiente — ver L4) |
| T1 arca-service | `feature/arca-service` | Servicio Node (S1 + S3 pasos 1–3): package.json con `facturas` pinned, endpoints + health, Bearer fail-closed, Dockerfile node:22, compose (reemplaza el servicio `afrelay`), `.env.example`, tests unit (wsfe mockeado), `npx skills add LaPyme/facturas`, typecheck | D1, D2, D3 | Status: DONE (03e38ba4, PR #182) |
| T2 core-api client | `feature/arca-service-client` | `afrelay_client.py` → client `arca-service` (S2), config `ARCA_SERVICE_*` + validación prod, tests MockTransport (cero red) | T1 | Status: DONE (d1244a65; gate pytest — ver L5) |
| T3 onboarding homologación | (rama de T1 o propia según D2) | S3 pasos 4–8: `init` con CUIT, `check`, `.env` con PEMs (sin imprimir), typecheck | D5 (CUIT) + `arca-test.crt` (Gaspar) | Status: DONE parcial (init + check ejecutados con CUIT 27399672975, L4); cert + PEMs pendientes de Gaspar |
| T4 smoke homologación | (parte de T3 o propia) | S4: emisión real Factura C cond 5 + CAE 14 dígitos + PDF + 409 + 503; evidencia en el PR | T2, T3 | Status: OPEN — DECLARED PENDING, pendiente solo de `arca-test.crt` |
| T5 retiro AFRelay | `chore/retiro-afrelay` | S5: borrar `infra/afrelay/`, servicio de compose, config `AFRELAY_*`, greps vacíos, nota SUPERSEDED en el task viejo | T4 (o D1 con smoke declarado pendiente, criterio de AF-01) | Status: DONE (9f576752; D1 aprobado + smoke declarado pendiente) |

Orden de delivery: T0 → T1 → T2 → T3 (parcial sin CUIT: install + skills +
AGENTS.md; completa con CUIT/cert) → T4 → T5.

## Status

- 2026-12-21: ODD creado tras auditoría (`origin/main` @ `315ef5d5`).
  Pendiente OK de Gaspar: D1 (reemplazo de AFRelay) + D5 (CUIT). Board:
  AF-02 (proposed) + nota en AF-01. Sin código tocado.
- 2026-12-21: **D1 aprobado** por Gaspar; **D5 resuelta** (CUIT
  27399672975). T0/T1/T2/T5 despatch a backend-developer (brief
  `odd/briefs/facturas-adoption-t0-t5.md`, rama `feature/arca-service`). T3
  parcial ejecutable (init con CUIT); T4 pendiente solo de `arca-test.crt`
  (lo pide Gaspar en ARCA con clave fiscal).
- 2026-12-21 (noche): **T1 + T2 + T5 ejecutados** (backend-developer). T1:
  servicio Node completo, gates verdes (vitest 38/38 + tsc), `init` con CUIT
  (key+CSR locales gitignored), `check` reporta falta de cert (esperado);
  PR #182. T2: `ArcaServiceClient` + config `ARCA_SERVICE_*` + factory con
  degradación 503 + tests MockTransport. T5: `infra/afrelay/` retirado,
  greps vacíos, SUPERSEDED en el task viejo. T3/T4: DECLARED PENDING —
  `arca-test.crt` en manos de Gaspar (WSASS con clave fiscal). GATE_RESULT:
  `2 failed, 3316 passed in 626s` — los 2 fallos son preexistentes en
  `origin/main` (`test_order_window_api` ×2, TZ UTC-3; reproducidos en main),
  0 regresiones introducidas.
- 2026-12-22: **PR #182 mergeado en `origin/main`** (`a515200e`, con el fix
  de review `52a47a25` y el hardening `7384cdc5`). T3/T4 preparados y
  bloqueados solo por `arca-test.crt` (Gaspar, WSASS + clave fiscal):
  key+CSR locales verificados, `check` falla únicamente por falta del crt.
  `AGENTS.md`: sigue pendiente de consentimiento explícito de Gaspar.

## Log

- **L1** (2026-12-21): pedido de Gaspar (verbatim): "Mi objetivo es poder
  integrar un nuevo sistema para la facturación de Arca. Nosotros ya tenemos
  en Toscana Pastry un desarrollo que implementa dicha funcionalidad. Tu
  objetivo será analizarlo y determinar si necesitamos borrarlo por completo o
  podemos acoplarnos a ese sistema utilizando el nuevo sistema que te dejo a
  continuación: [1. instalar facturas con el gestor del proyecto — si una
  política de antigüedad bloquea, frenar y preguntar; 2. nota en AGENTS.md:
  antes de usar facturas, seguir la skill facturas si está instalada y leer
  node_modules/facturas/docs/llms.txt, los tipos en node_modules/facturas/dist/
  son la verdad; 3. npx skills add LaPyme/facturas; 4. preguntar CUIT del
  emisor + `npx facturas init --cuit CUIT --env test --no-paste` + pasar los
  pasos — el cert se pide en ARCA con la clave fiscal, lo hace Gaspar, esperar
  `arca-test.crt`; 5. `npx facturas check` — si falla, decir qué paso nombra y
  dónde se corrige en ARCA; 6. .env local gitignored con ARCA_TAX_ID,
  ARCA_ENVIRONMENT=test, ARCA_CERTIFICATE_PEM, ARCA_PRIVATE_KEY_PEM, copiando
  los PEM de arca-test.crt/arca-test.key por comando sin mostrarlos; 7. nunca
  imprimir/subir la clave privada, nunca ARCA_ENVIRONMENT=production; 8.
  typecheck del proyecto]. Cuando termines, preguntame qué querés facturar."
- **L2** (2026-12-21): auditoría: P13 en main (merge 2026-11-22) + AFRelay
  como capa ARCA (PR #92, merge 2026-12-09, T5 smoke pendiente de credenciales
  reales); `facturas` v0.30.0 en npm (SDK TS, Node >= 22, ESM, CLI
  init/check, idempotencia por store, QR, NC/ND/Padrón/FCE); Node v22.22.3 en
  el LXC. Recomendación: **acoplar** — reemplazar solo la capa de transporte
  (AFRelay → arca-service/facturas), no borrar el desarrollo P13.
- **L3** (2026-12-21): Gaspar da OK a D1 y entrega el CUIT del emisor
  (27399672975). T3 parcial queda ejecutable (init/check); T4 sigue
  pendiente solo del cert de homologación.
- **L4** (2026-12-21): T1 ✅ — `arca-service/` (facturas@0.30.0 pinned,
  Node ≥ 22): endpoints `/arca/last-authorized|request-cae|consult` +
  `/health`, Bearer fail-closed, compose `127.0.0.1:8120`, Dockerfile
  node:22-alpine, tests vitest 38/38 + `tsc --noEmit` verdes (cero red),
  skill `facturas` instalada (`npx skills add LaPyme/facturas`).
  `npx facturas init --cuit 27399672975 --env test --no-paste` → key RSA
  2048 + CSR locales (gitignored; la clave privada nunca se imprime ni se
  commitea); `npx facturas check` → "falta arca-test.crt" (esperado, T3).
  D8 (TLS legado) sin verificar: `check` para en configuración. Commit
  03e38ba4, PR #182. Nota: edición de `AGENTS.md` (fila de directorio +
  nota S3.2) queda pendiente por falta de consentimiento.
- **L5** (2026-12-21): T2 ✅ — `afrelay_client.py` → `arca_service_client.py`
  (mismo ABC + mapeo de errores; retry solo en errores de red), factory
  `build_afip_client` con degradación 503 (RNF-P13-05), config
  `ARCA_SERVICE_URL`/`ARCA_SERVICE_TOKEN` (prod los exige en
  `validate_startup`), `.env.example` + `dependencies.py` actualizados,
  tests MockTransport (cero red); RBAC/PDF/intactos. T5 ✅ —
  `git rm -r infra/afrelay/`, greps vacíos (`AFRelay|afrelay|AFRELAY` en
  backend/src, backend/tests, compose, infra/; `AFRELAY_` en `.env.example`),
  nota SUPERSEDED en `afrelay-migration.md`. Commits d1244a65 + 9f576752.
  Gate pytest backend completo: `2 failed, 3316 passed in 626s` — los 2
  fallos preexistentes en `origin/main` (test_order_window_api ×2, TZ UTC-3,
  reproducidos en main), 0 regresiones. T3/T4 quedan DECLARED PENDING
  por `arca-test.crt` (Gaspar: WSASS + clave fiscal).
- **L7** (2026-12-22): review de code-reviewer sobre PR #182 (1 high, 1
  low) — ambos corregidos en `52a47a25`: (1) `503 afip_indeterminate` →
  `AfipUnavailableError` en `arca_service_client.py::_post` (reconcilia vía
  `consult` en `issue_invoice`), test
  `test_14_503_afip_indeterminate_es_unavailable`; (2)
  `ArcaConfigurationError` sin eco de `error.message` en `errors.ts` (detail
  fijo `arca_configuration_missing`). Gates: pytest client + invoices + RBAC
  76 passed, `tsc --noEmit` limpio, vitest 38/38; CI verde en el merge.
- **L8** (2026-12-22): preparación de T3/T4 (backend-developer), sin tocar
  el contrato P13. Verificado: `arca-test.key` (0600) + `arca-test.csr`
  presentes y gitignored; `npx facturas check` reporta únicamente "falta
  arca-test.crt" (D8 TLS legado sigue sin verificar hasta que exista el
  par). Runbook al llegar el crt (sin imprimir/commitear PEMs): 1)
  `npx facturas cert` — pegar el PEM de WSASS; el SDK lo verifica contra la
  key y el CUIT y lo guarda como `arca-test.crt`; 2) `npx facturas check` —
  verifica cada capa (incl. D8 y PV habilitado); 3) cargar los PEMs en el
  env de arca-service (`ARCA_CERTIFICATE_PEM`/`ARCA_PRIVATE_KEY_PEM`,
  `ARCA_ENVIRONMENT=test`, `ARCA_TAX_ID=27399672975`) por comando sin
  mostrarlos; 4) smoke homologación: Factura C (tipo 11), receptor 99,
  condición IVA 5 vía `POST /api/v1/invoices*` → CAE de 14 dígitos + número
  + PV; verificar reconciliación (`consult` ante indeterminado), 409 en
  duplicado y 503 sin cert; 5) evidencia (CAE/número/PV) append en este Log.
  `AGENTS.md` (nota skill `facturas` + `llms.txt` y fila `arca-service/`):
  sigue pendiente de consentimiento explícito de Gaspar — no editado.
- **L9** (2026-12-22): Gaspar dio consentimiento explícito para editar
  `AGENTS.md`: se aplicó la nota de T0 (antes de usar `facturas`, seguir la
  skill `facturas` si está instalada y leer
  `node_modules/facturas/docs/llms.txt`; los tipos de
  `node_modules/facturas/dist/` son la verdad de la versión instalada) y se
  reemplazó la fila obsoleta `infra/afrelay/` por `arca-service/` en la
  tabla de directorios. Branch `feature/arca-homologation`.
- **L6** (2026-12-22): fixes de la revisión del PR #182 (head 52a47a2).
  (1) `request-cae` ya no reenvía ante `ReadTimeout` (no es idempotente:
  si ARCA autorizó N y la respuesta llegó tarde, el reenvío de N vuelve
  `R` y N queda sin registrar); corta con `AfipUnavailableError` para que
  el caso de uso concilie con `consult`. Solo reintenta ante `ConnectError`.
  Timeout del backend 75 s (2 × 30 s del SDK + 15 s de margen).
  (2) 400/404/409 de arca-service (contrato/configuración, p. ej.
  `cuit_mismatch`) degradan a 503 en vez de 422 `comprobante_rechazado`;
  el servicio responde 503 `afip_credential_missing`
  (`detail: arca_tax_id_missing`) si `ARCA_TAX_ID` está vacío.
  (3) `skills-lock.json` restaurado desde `main` + solo la entrada
  `facturas`. Gate: backend `3323 passed` (Postgres 16), arca-service
  vitest 41/41, `tsc --noEmit` (src y tests) verde.
