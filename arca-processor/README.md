# arca-processor — Ingesta y OCR de comprobantes ARCA

Servicio standalone de gestión de documentos ARCA (PDF/imagen): upload,
extracción de datos (texto embebido → OCR → QR), matching contra facturas
esperadas (Excel AFIP), reconciliación y export.

**Origen:** copia de [`genuinefafa/procesador-contable`](https://github.com/genuinefafa/procesador-contable)
(MIT, LICENSE incluido). Variante **headless**: la SPA SvelteKit del repo
original no se copia ni se compila — la UI de administración vive en el
frontend Chakra de `toscana-pastry` (`/admin/arca`), que consume este API.

## Stack

Bun + Hono (API) · SQLite (`bun:sqlite` + Drizzle) · tesseract.js (OCR,
idioma `spa`, tessdata_best) · zxing-wasm (QR RG 4291-2018) · pdf-parse /
pdf-to-img / sharp / heic-convert / exceljs · Zod.

Arquitectura del servicio: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Cómo arrancarlo

```bash
cd arca-processor
cp .env.example .env      # definir ARCA_API_TOKEN (lo exige el middleware)
docker compose up -d --build
```

- Escucha en `127.0.0.1:8200` (solo loopback; configurable con `ARCA_PORT`).
- Health: `GET /api/_hono/health`.
- Estado (SQLite + uploads) en el volumen `arca-processor-data`.

Es un **proyecto compose independiente** del compose raíz de toscana-pastry:
si el proceso muere, muere solo el módulo ARCA y el core del sistema no se
ve afectado (la UI admin muestra estado de error elegante).

## Variables de entorno

| Variable | Default | Descripción |
|----------|---------|-------------|
| `ARCA_PORT` | `8200` | Puerto del host (mapeo a 3000 del container). |
| `ARCA_API_TOKEN` | — (obligatorio) | Token Bearer para `/api/*` (middleware). |
| `ARCA_CORS_ORIGIN` | `http://localhost:3000` | Origins permitidos (el navegador ya no lo llama: solo pruebas locales). |
| `COMPANY_CUIT` | — | CUIT de la empresa; rechaza Excel de otro CUIT. |
| `DB_PATH` | `/app/data/database.sqlite` | Ruta del SQLite (volumen). |

## Integración con el frontend

El navegador nunca llama a este servicio. El backend de `toscana-pastry`
expone `/api/v1/admin/arca/*` (solo rol admin) y reenvía cada llamada con el
token, que vive solo en el backend:

- `ARCA_PROCESSOR_URL` → `http://127.0.0.1:8200/api`
- `ARCA_API_TOKEN` → el mismo `ARCA_API_TOKEN`

Nunca pongas el token en una variable `NEXT_PUBLIC_*`: Next.js la mete en el
JS que descarga el navegador.

Módulo: `frontend/src/modules/arca/` (types/schema/service) +
`frontend/src/app/admin/arca/*` (UI, solo rol admin).

## API (resumen)

`/api/files` · `/api/invoices` (upload, process, qr-paste, tax-lines, export) ·
`/api/expected-invoices` (import Excel AFIP, matching, balances,
arca-breakdown) · `/api/comprobantes` · `/api/emisores` · `/api/categories` ·
`/api/issued-invoices` · `/api/invoices-known` · `/api/reconciliation`
(tax-breakdown) · `/api/reconciliation/consistency` · `/api/stats`.
Detalle por endpoint: `odd/tasks/arca-doc-processing.md` (ODD) y
`docs/ARCHITECTURE.md`.

## Flujo de extracción

1. **PDF_TEXT** — si el PDF tiene capa de texto (facturas digitales de ARCA),
   se extrae por regex sobre el texto. Rápido y preciso.
2. **OCR** — si es escaneado (imagen/PDF sin texto), tesseract.js `spa`
   sobre el render del PDF.
3. **QR** — `POST /api/invoices/qr-paste/:fileId` con la URL del QR
   (RG 4291-2018) como último recurso.

Post-extracción: matching contra facturas esperadas (CUIT+tipo+# exacto, o
CUIT+fecha+$ como candidatos) → auto-completado o selección manual →
confirmación en la UI.

## Desarrollo (sin Docker)

Requiere [Bun](https://bun.sh) ≥ 1.3:

```bash
bun install
bun run dev:hono        # API en http://localhost:3000
bun test                # suite del servidor (vitest sobre bun:sqlite)
bun run db:migrate      # migraciones Drizzle
```

Facturas de ejemplo para probar: [`examples/facturas/`](examples/facturas/).

## Modificaciones declaradas respecto al repo fuente

1. `server/http/app.ts`: guard en el SPA fallback — sin `client/build/`
   (headless), las rutas no-API responden 404 en vez de lanzar.
2. `package.json` (raiz): scripts que referenciaban el workspace `client`
   apuntan al server; `docker:*` usan `docker compose` (v2).
3. `scripts/ci-check.sh`: sin pasos del cliente Svelte.
4. `Dockerfile`: no copia `client/build`; copia `@types/`.
5. `docker-compose.yml` / `.env.example`: standalone (loopback, volumen
   `arca-processor-data`, fail-closed con token).

Todo lo demás es verbatim del repo fuente.
