# arca-service

Thin ARCA (WSFEv1) transport layer for Toscana Pastry, built on the
[`facturas`](https://github.com/LaPyme/facturas) SDK (pinned exactly
`0.30.0`, pre-1.0: never a range). Replaces the former AFRelay service.
The public P13 contract of the backend is unchanged; this service only swaps
the transport behind `AfipClient`.

Node >= 22, ESM, plain `node:http` (no framework — the surface is 4 routes;
keeps the dependency tree minimal). Loopback-only, Bearer fail-closed.

## Routes

| Route | Body | Success response |
|---|---|---|
| `GET /health` | — | `200 {"ok": true}` (exempt from auth) |
| `POST /arca/last-authorized` | `{"cuit", "punto_venta", "tipo_cbte"}` | `200 {"last_authorized": int}` |
| `POST /arca/request-cae` | `{"cuit", "fe_cae_req": <FeCAEReq dict of build_fe_cae_request>}` | `200 {"resultado": "A"\|"R", "cae"?, "cae_vto"?, "observaciones": []}` |
| `POST /arca/consult` | `{"cuit", "punto_venta", "tipo_cbte", "numero"}` | `200 {"resultado", "cae"?, "cae_vto"?, "observaciones": []}` |

`last_authorized` is ARCA's last authorized voucher number (0 when nothing was
authorized yet), derived as `getNextVoucherNumber − 1` — the same semantics the
SDK facade uses. `cuit` in every body must match `ARCA_TAX_ID` (configuration
drift guard → `409 {"error": "cuit_mismatch"}`).

Fiscal outcomes (authorized/rejected) are answers, not errors: `resultado`
carries them with HTTP 200.

## Error contract (T2 is written against this)

All errors are JSON `{"error": "<code>", ...}`:

| HTTP | `error` | When |
|---|---|---|
| 400 | `bad_request` | Malformed body/JSON or invalid fields (`message` may be included) |
| 401 | `unauthorized` | Missing/wrong Bearer token |
| 404 | `not_found` | Unknown path |
| 409 | `cuit_mismatch` | Requested CUIT ≠ `ARCA_TAX_ID` |
| 413 | `payload_too_large` | Body > 256 KiB |
| 500 | `internal_error` | Unknown failure (details logged server-side only) |
| 502 | `afip_unavailable` | ARCA transport/soap/service failure — safe for core-api to reconcile or surface as unavailable (`detail` may carry the SDK error name) |
| 503 | `service_disabled` | No `ARCA_SERVICE_TOKEN` configured (fail-closed) |
| 503 | `afip_credential_missing` | ARCA credentials absent or rejected (`detail: "arca_authentication_rejected"` for auth failures, `"arca_tax_id_missing"` when `ARCA_TAX_ID` is empty) |
| 503 | `afip_indeterminate` | WSFE outcome indeterminate — core-api must reconcile via `consult`, never blind-retry (`reason` carries the SDK reason) |

Never leaks PEM material, keys, tokens or stack traces.

## Idempotency (v1)

No external store. core-api owns idempotency (`unique(order_id)`); the SDK's
in-memory WSAA cache is enough for a single loopback instance. A
`createPostgresStore` upgrade only matters if this service becomes
multi-instance (ODD decision D7).

## Configuration (env)

| Variable | Required | Notes |
|---|---|---|
| `ARCA_SERVICE_TOKEN` | yes (business routes) | Bearer token shared with core-api. Missing ⇒ `503 service_disabled` (fail-closed). |
| `ARCA_TAX_ID` | yes | Issuer CUIT (`27399672975` for homologación). |
| `ARCA_ENVIRONMENT` | no | `test` (default) or `production`. **production is refused at startup.** |
| `ARCA_CERTIFICATE_PEM` | for issuing | PEM **content** (not a path), as the SDK reads it from env. |
| `ARCA_PRIVATE_KEY_PEM` | for issuing | PEM content. Never printed, never committed. |
| `ARCA_SERVICE_PORT` | no | Default `8000`. |
| `ARCA_SERVICE_BIND` | no | Default `127.0.0.1`. |

Without credentials the process still starts: every business call fails closed
with `503 afip_credential_missing` instead of crashing (degradation invariant,
RNF-P13-05).

## Local onboarding (homologación)

```bash
cd arca-service
npx facturas init --cuit 27399672975 --env test --no-paste   # generates key + CSR
# Gaspar requests the certificate in ARCA with his clave fiscal -> arca-test.crt
npx facturas check                                            # names the failing layer
```

Copy the PEMs into `.env` (gitignored) with a command, without printing them:

```bash
ARCA_CERTIFICATE_PEM="$(cat arca-test.crt)" ARCA_PRIVATE_KEY_PEM="$(cat arca-test.key)" # paste into .env manually
```

## Gates

```bash
npm run typecheck   # tsc --noEmit (src + tests)
npm test            # vitest run (wsfe mocked, zero network)
```