# Tarea: Procesamiento de documentos ARCA (OCR) en el panel admin

**Objetivo:** integrar el proyecto `genuinefafa/procesador-contable` (servicio de
ingesta + OCR de comprobantes ARCA) en la sección **admin** de toscana-pastry,
como módulo Chakra independiente, para gestionar PDFs e imágenes de facturas ARCA
y ejecutar el procedimiento OCR que extrae los datos de cada comprobante.

**Baseline:** `origin/main` en `6176f34` (2026-12-14, post-merge de #119 y #121).

## Estado actual

- El repo fuente (v0.2.0, MIT) es fullstack: servidor **Bun + Hono** (~75
  endpoints, 12 routers) sobre **SQLite** (bun:sqlite + Drizzle beta),
  extracción **PDF_TEXT → OCR** (tesseract.js, spa) → **QR** (zxing-wasm, RG
  4291-2018), y cliente **SvelteKit 5** (descartado para la integración).
- El servidor **no tiene auth ni CORS** (verificado: 0 referencias en
  `server/http`). Env que usa: `PORT` (default 3000), `DB_PATH`, `COMPANY_CUIT`,
  `BANK_DATA_DIR`.
- `server/http/app.ts` sirve `client/build/` como SPA (serveStatic + fallback);
  el fallback lanza si `client/build/index.html` no existe → la variante headless
  lo guarda (única modificación declarada al código del repo fuente).
- En toscana-pastry la sección admin vive en `frontend/src/app/admin/*`
  (ProtectedRoute `requiredRole="admin"`), patrón de módulos en
  `frontend/src/modules/<modulo>/{types,schema,service}.ts`, env
  `NEXT_PUBLIC_API_URL`, y microservicios ARCA preexistentes en `infra/afrelay`
  (e-facturación WSAA/WSFEv1 — **no** ingesta OCR) y `pdfgenerator/`
  (FastAPI separado, precedented para servicios standalone).
- No existe hoy ninguna integración de ingesta OCR en toscana-pastry.

## Spec

- **S1 (pedido del usuario):** el admin debe poder visualizar la opción de
  procesamiento de documentos ARCA en el panel y usar **todas las herramientas**
  que ofrece el servicio: upload de PDF/imagen, OCR + QR, review y confirmación
  de datos extraídos, import Excel AFIP + matching + balances, facturas con tax
  lines + export, emisores, categorías, reconciliación (consistency + tax
  breakdown) y estadísticas.
- **S2 (aislamiento):** la feature es un **contenedor separado de
  docker-compose** (proyecto compose propio), sin acoplar al sistema core: si el
  proceso muere, muere solo el módulo ARCA y la UI muestra estado de error
  elegante; el compose raíz de toscana-pastry no se modifica.
- **S3 (UI):** diseño según `DESIGN.md`, componentes Chakra UI v3 (MCP
  chakra-ui obligatorio al incorporar UI).
- **S4 (delivery):** chain de PRs de ≤800 líneas c/u (código propio), git flow,
  PRs draft, Kanvas registrado por tarea.

## Reference — contrato API del servicio (grupo por dominio)

Base: `http://<host>:8200/api`. Todos los responses JSON; errores
`{success:false,error}` con 400/404/422 (o `{detail}` vía Zod).

- **files** (`/api/files`): `GET /` (listado `FileStatus`: fileName, fileSize,
  uploadedAt, exists, processed, invoice?, extraction?), `GET /hash/:hash`,
  `GET /:id/matches`, `GET /:id` (con preview/previewUrl), `PATCH /:id`,
  `DELETE /:id`, `GET /*` (archivo binario por ruta relativa).
- **invoices** (`/api/invoices`): `GET /`, `GET /search`, `POST /export`
  (excel/csv), `POST /upload` (multipart: `files` múltiple, `categoryId?`;
  formatos PDF/JPG/JPEG/PNG/TIF/TIFF/WEBP/HEIC/HEIF, máx 10MB; response
  `{success, uploadedFiles:[{fileId,name,size,path,hash,hashPreview}],errors[]}`),
  `GET /pending`, `POST /process` (`{fileIds:number[],method?:'ocr'|'pdf_text'|'qr'}`),
  `POST /qr-paste/:fileId` (`{qrUrl}` → `{success,extraction:{confidence,data}}`),
  `POST /from-file/:fileId` (crea invoice desde extracción), `PATCH /:id/emisor`,
  `GET /:id`, `PATCH /:id` (edición/confirmación de datos), `DELETE /:id`,
  `GET /:id/tax-lines`, `PUT /:id/tax-lines`.
- **expected-invoices** (`/api/expected-invoices`): `GET /`, `POST /`,
  `POST /import` (xlsx AFIP por batch), `GET /search`, `GET /template`
  (plantilla descargable), `GET|POST|PATCH|DELETE /:id/balance`,
  `DELETE /:id/balance/:memberId`, `POST /:id/match` (match CUIT+tipo+# exacto /
  CUIT+fecha+$ candidatos), `GET /:id/arca-breakdown`, `GET /:id`, `PATCH /:id`.
- **comprobantes** (`/api/comprobantes`): `GET /` (hub), `GET /:id/file`.
- **emisores** (`/api/emisores`): CRUD + `GET /:id/archivos` +
  `POST /:id/archivos/rename`.
- **categories** (`/api/categories`): `GET /`.
- **issued-invoices** (`/api/issued-invoices`): `GET /` (facturas propias de la
  empresa por COMPANY_CUIT).
- **invoices-known** (`/api/invoices-known`): `GET /`, `POST /category`.
- **reconciliation** (`/api/reconciliation`): `GET /tax-breakdown`,
  `POST /tax-breakdown/complete`, `GET /tax-breakdown/:invoiceId`,
  `POST /:invoiceId/normalize`, `PUT|DELETE /:invoiceId/ack`.
- **consistency** (`/api/reconciliation/consistency`): `GET /:invoiceId`,
  `POST /:invoiceId/category`, `PUT|DELETE /:invoiceId/ack`.
- **stats** (`/api/stats`): `GET /summary`.
- **health**: `GET /api/_hono/health`.
- **Modelo de datos** (shared/src/types): `Invoice` (emitterCuit, issueDate,
  invoiceType código ARCA numérico, pointOfSale, invoiceNumber,
  fullInvoiceNumber "A-0001-00000123", total, currency, fileId, categoryId,
  expectedInvoiceId), `ExtractionResult` (success, confidence, data{cuit,
  emitterName, date, invoiceType, documentKind, pointOfSale, invoiceNumber,
  total}, errors, method, templateUsed), `Emitter` (cuit 11 dígitos, name,
  displayName, aliases, active, totalInvoices...), `FileStatus` (ver arriba).
  Money: `total` es número (pesos); la UI formatea es-AR con 2 decimales.

## Design (módulo Chakra, DESIGN.md)

Patrones fuente: flat ledger, sin sombras, coral como único acento, tokens
semánticos, `Table size="sm" variant="outline"` striped en `Table.ScrollArea`,
copias es-AR, tabular-nums, empty state encajonado (padding 6px 40px, icono
lucide, primary + link secundario).

- **Hub `/admin/arca`**: encabezado "Documentos ARCA" + subtítulo; fila de estado
  del servicio (punto verde "Conectado" / rojo "Servicio no disponible" +
  "Reintentar"); grid 2×2 de accesos (Documentos, Facturas, Facturas esperadas,
  Gestión) como botones Chakra con icono lucide. Si el health falla: estado vacío
  con instrucción de arranque del contenedor (no bloquea el resto del admin).
- **Documentos `/admin/arca/documentos`**: zona de upload (drag & drop + input
  múltiple, `POST /invoices/upload`), tabla de archivos (nombre, tamaño,
  fecha, hash corto, estado: subido/procesado/facturado con color semántico,
  actions), botón "Reconocer" (process) por fila y masivo, delete con confirm
  AlertDialog.
- **Detalle `/admin/arca/documentos/[id]`**: preview PDF/imagen a la izquierda
  (desde `GET /api/files/*`), panel derecho: datos extraídos editables
  (emisor, fecha, tipo, punto de venta, número, total) con confianza por campo,
  botón "Confirmar" (PATCH), "Pegar URL de QR" (qr-paste), tax lines (detalle
  impositivo) editable, badge de método de extracción (OCR/PDF_TEXT/QR).
- **Facturas `/admin/arca/facturas`**: listado con búsqueda (emisor, tipo,
  período, número), tabla, detalle con tax lines + export (excel/csv), cambio de
  emisor, delete.
- **Esperadas `/admin/arca/esperadas`**: botones "Descargar plantilla" + "Importar
  Excel AFIP", listado por batch, matching (candidatos con selección), balance
  por miembro, arca-breakdown.
- **Gestión `/admin/arca/gestion`**: pestañas Chakra — Emisores (CRUD),
  Categorías (listado), Reconciliación (tax-breakdown + consistency + acks),
  Estadísticas (cards de summary).

## Decisions

| ID | Decisión | Opción elegida | Alternativas | Notas |
|----|----------|----------------|--------------|-------|
| D1 | Módulo bank | **Definido** (fuera del scope de esta cadena) | Incluir 2-3 PRs extra | El pedido es "gestión de documentos ARCA"; bank (estados bancarios, clasificación) es dominio distinto. Se declara en el ODD y puede entrar como follow-up. |
| D2 | Auth del servicio | **Token `ARCA_API_TOKEN` + CORS `ARCA_CORS_ORIGIN`** (middleware ~20 líneas) | Solo bind 127.0.0.1 | Fail-closed (sin default), patrón afrelay. Defensa en profundidad a costo mínimo. |
| D3 | Puerto host | **127.0.0.1:8200** (mapeo 8200:3000) | 3000/8080 (ocupados por otros servicios) | 8200 libre; bind solo loopback. |
| D4 | Cap de 800 líneas vs import | **PR2 = import bulk** (diff >800 por diseño: es copia verbatim del repo ajeno) | Dividir el import por directorio | El cap se aplica al código propio de cada PR (Dockerfile, compose, README, middleware, frontend). Se declara en el body del PR. |
| D5 | Variant headless del Dockerfile | **Compila solo el servidor** (sin `client/build`) | Mantener el cliente Svelte | La UI es Chakra en el frontend Next; la SPA Svelte duplicaría superficie. Única modificación al código fuente: guard en `getIndexHtml()`. |

**Pendiente OK del usuario:** D1 (definir bank), D2 (token), D4 (bulk import).
Confirmadas por timeout de clarify 2026-12-14 y flaggeadas para veto en el
reporte; la cadena se construye sobre las recomendaciones.

## Tasks

Cada task = 1 PR draft, base de la siguiente (stacked). Commits pequeños,
mensajes descriptivos, sin work-in-progress.

- **T0 (AR-01) — ODD de integración** · branch `docs/arca-integration`
  · `odd/tasks/arca-doc-processing.md` (este archivo) + registro Kanvas (grupo AR)
  · Commits: 1 · Deps: — · Status: DONE
- **T1 (AR-02) — Import del servicio** · branch `feature/arca-processor-import`
  · `arca-processor/{server,shared,package.json,bun.lock,.dockerignore,README.md,.env.example}` +
    `arca-processor/docker-compose.yml` (standalone: build local, `127.0.0.1:8200:3000`,
    volumen `arca-processor-data`, env `ARCA_API_TOKEN`/`ARCA_CORS_ORIGIN`) +
    `arca-processor/Dockerfile` (headless, oven/bun:1-alpine)
  · Commits: 2 (vendoring; infra) · Deps: T0 · Status: OPEN
- **T2 (AR-03) — Security del servicio** · branch `feature/arca-processor-security` (sobre T1)
  · Middleware `arca-processor/server/http/auth.ts` (Bearer token + allowlist CORS) +
    registro en `app.ts` + tests vitest (`arca-processor/server/tests/unit/auth.test.ts`)
  · Commits: 2 · Deps: T1 · Status: OPEN
- **T3 (AR-04) — Módulo frontend: service core** · branch `feature/arca-frontend-service` (sobre main)
  · `frontend/src/modules/arca/{types,schema,service}.ts` core (health, files,
    invoices, comprobantes, stats) + tests (fetch mockeado) + `frontend/.env.example`
    (NEXT_PUBLIC_ARCA_URL / NEXT_PUBLIC_ARCA_TOKEN; reemplazadas el 2026-12-19 por el
    proxy del backend, ver Log)
  · Commits: 2-3 · Deps: T0 · Status: OPEN
- **T4 (AR-05) — Módulo frontend: service extensión** · branch `feature/arca-frontend-service2` (sobre T3)
  · Extensión del service: expected-invoices, emisores, categories,
    reconciliation (consistency + tax-breakdown), issued/known + tests
  · Commits: 2 · Deps: T3 · Status: OPEN
- **T5 (AR-06) — Nav + hub** · branch `feature/arca-frontend-nav` (sobre T4)
  · `ADMIN_LINKS` en `components/layout/Navbar.tsx` (+test) + `app/admin/arca/page.tsx`
    (hub, health-check, estados)
  · Commits: 2 · Deps: T4 · Status: OPEN
- **T6 (AR-07) — UI Documentos** · branch `feature/arca-frontend-documentos` (sobre T5)
  · `app/admin/arca/documentos/page.tsx` + `components/arca/DocumentUpload.tsx` +
    `DocumentTable.tsx` (+tests)
  · Commits: 2 · Deps: T5 · Status: OPEN
- **T7 (AR-08) — UI Detalle + OCR** · branch `feature/arca-frontend-detail-ocr` (sobre T6)
  · `app/admin/arca/documentos/[id]/page.tsx` + `components/arca/DocumentDetail.tsx`
    (preview, proceso OCR, edición de campos, confirmación, QR paste, tax lines) + tests
  · Commits: 2 · Deps: T6 · Status: OPEN
- **T8 (AR-09) — UI Esperadas** · branch `feature/arca-frontend-esperadas` (sobre T7)
  · `app/admin/arca/esperadas/page.tsx` + `components/arca/ExpectedInvoices.tsx`
    (plantilla, import xlsx, matching, balances, breakdown) + tests
  · Commits: 2 · Deps: T7 · Status: OPEN
- **T9 (AR-10) — UI Facturas** · branch `feature/arca-frontend-facturas` (sobre T8)
  · `app/admin/arca/facturas/page.tsx` + `facturas/[id]/page.tsx` +
    `components/arca/Invoices*.tsx` (listado, búsqueda, tax lines, export) + tests
  · Commits: 2 · Deps: T8 · Status: OPEN
- **T10 (AR-11) — UI Gestión** · branch `feature/arca-frontend-gestion` (sobre T9)
  · `app/admin/arca/gestion/page.tsx` + `components/arca/{Emitters,Reconciliation,Stats}.tsx`
    (emisores CRUD, categorías, reconciliación, stats) + tests
  · Commits: 2 · Deps: T9 · Status: OPEN

## Test cases (authoritative)

- **Servicio (T1):** `tsc -b` (shared+server) limpio; subset unit tests puros en
  Node 22 (vitest sin `--bun`); tests con bun:sqlite declarados pendientes de
  bun (no instalado en LXC, pendiente aprobación). Docker build pendiente de
  ambiente de Gaspar (sin docker en LXC).
- **Security (T2):** request sin token → 401; con token → 200; origin no en
  allowlist → sin cabeceras CORS; health exempto de token.
- **Frontend (T3-T10):** `npx vitest run src/modules/arca` +
  `npx tsc --noEmit` (filtrar `.next`) + `npx eslint` sobre archivos tocados +
  `npm run build` (gate real; SecurityFatalError → re-correr). Navbar test:
  "Documentos ARCA" presente solo para rol admin.
- **E2E final (manual, ambiente de Gaspar):** arrancar `arca-processor`
  (compose), subir 1 PDF de `examples/facturas/` (repo fuente) → Reconocer →
  verificar datos extraídos (CUIT, tipo, punto de venta, número, total) →
  confirmar → ver factura en listado.

## Status

Baseline `6176f34`. Orden recomendado: T0 → T1 → T2 (servicio) y en paralelo
T3 → T4 → T5 → T6 → T7 → T8 → T9 → T10 (frontend). Todo Kanvas (grupo AR)
propuesto; espera approval humana de Gaspar en el navegador; se avanza con
notes de progreso mientras tanto.

## Log

- **L1 (2026-12-14, Gaspar):** "integrar el proyecto
  https://github.com/genuinefafa/procesador-contable a la sección de admin de
  toscana-pastry para realizar la gestión de documentos PDF o imágenes de
  facturas de ARCA y el posterior procedimiento utilizando OCR para obtener los
  datos de dicha factura. Debes analizar que el stack tecnológico es distinto
  al utilizado por toscana-pastry y cuál sería la manera menos costosa,
  arquitectónicamente correcta para incorporarlo al panel del admin. Otro
  objetivo es que está feature debe ser un contenedor separado de
  docker-compose, con el objetivo de no acoplarlo al sistema core de
  toscana-pastry y que sea un módulo independiente que, si falla, no falle
  toscana-pastry. Debes modificar el diseño de la ui siguiendo los lineamientos
  definidos en el DESIGN.md y utilizando chakra-ui para los componentes de ui.
  El output final será poder visualizar la opción de procesamientos de
  documentos de ARCA en el panel de Admin y poder hacer uso de todas las
  herramientas que actualmente ofrece. Incorporarlo al proyecto creando un
  chain de prs de no mas de 800 líneas c/u. Utilzka el workflow de trabajo
  ub-mode"
- **L2 (2026-12-14, hermes):** análisis de stacks completado (fuente:
  Bun+Hono+SQLite+tesseract.js+zxing-wasm+SvelteKit; destino:
  Next.js+Chakra v3+FastAPI+Postgres). Decisión: conservar el servidor tal cual
  como contenedor standalone (precedente pdfgenerator), descartar cliente
  Svelte, UI nueva en Chakra. Contratos API mapeados (12 routers, ~75
  endpoints). Env del servicio: PORT/DB_PATH/COMPANY_CUIT/BANK_DATA_DIR. El
  SPA fallback de app.ts lanza sin client/build → guard declarado (D5).
  Decisiones D1-D5 registradas (ver Decisions).
- **L3 (2026-12-19):** `NEXT_PUBLIC_ARCA_TOKEN` exponía el token en el JS del
  navegador (lo detectó `frontend/src/public-env.test.ts`, US-SEC-17). Fix: el
  backend expone `/api/v1/admin/arca/*` (solo admin) y reenvía a
  arca-processor con `ARCA_API_TOKEN`, variable solo de servidor. El frontend
  llama al proxy con la cookie de sesión; se borran `NEXT_PUBLIC_ARCA_URL` y
  `NEXT_PUBLIC_ARCA_TOKEN`.
- **L4 (2026-12-19):** revisión de #176: el proxy dejaba pasar `files/%2Fproc/...`
  y `GET /api/files/*` del processor servía rutas absolutas (podía leer
  `/proc/self/environ` con el token). Fix: el proxy rechaza rutas absolutas,
  codificadas (también doble encoding) y con `..`; el processor solo sirve
  archivos dentro de `data/` (`utils/data-file-path.ts`). La descarga cortada a
  mitad ahora cierra siempre la conexión con el processor.
