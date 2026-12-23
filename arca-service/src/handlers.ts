import { HttpError } from "./errors.js";
import { wsfeRequestToIssueInput } from "./mapping.js";
import type {
  ConsultRequest,
  ConsultResponse,
  LastAuthorizedResponse,
  RequestCaeRequest,
  RequestCaeResponse,
  ServiceContext,
} from "./types.js";

interface FiscalIssue {
  code?: string;
  message: string;
}

function formatIssues(issues: FiscalIssue[]): string[] {
  return issues.map((issue) => (issue.code ? `${issue.code}: ${issue.message}` : issue.message));
}

function requireRecord(body: unknown): Record<string, unknown> {
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    throw new HttpError(400, { error: "bad_request", message: "body must be a JSON object" });
  }
  return body as Record<string, unknown>;
}

function requirePositiveInt(record: Record<string, unknown>, field: string): number {
  const value = record[field];
  if (typeof value !== "number" || !Number.isInteger(value) || value <= 0) {
    throw new HttpError(400, { error: "bad_request", message: `field ${field} must be a positive integer` });
  }
  return value;
}

/**
 * Validates the issuer CUIT sent by core-api against the CUIT configured in
 * this deployment. A mismatch means configuration drift: refuse instead of
 * issuing under the wrong taxpayer. Without a configured CUIT the deployment
 * lacks a credential, which the backend degrades as unavailable (503).
 */
function requireIssuerCuit(record: Record<string, unknown>, taxId: string): void {
  if (!taxId.trim()) {
    throw new HttpError(503, { error: "afip_credential_missing", detail: "arca_tax_id_missing" });
  }
  const cuit = record["cuit"];
  if (typeof cuit !== "string" || !/^\d{11}$/.test(cuit.replaceAll("-", ""))) {
    throw new HttpError(400, { error: "bad_request", message: "field cuit must be an 11-digit CUIT" });
  }
  if (cuit.replaceAll("-", "") !== taxId.replaceAll("-", "")) {
    throw new HttpError(409, { error: "cuit_mismatch" });
  }
}

/**
 * ARCA's last authorized voucher number for a point of sale (0 when nothing
 * was authorized yet). The SDK exposes `getNextVoucherNumber` (FECompUltimoAutorizado + 1);
 * its own facade derives last = next - 1, and this service keeps that exact
 * semantics so the backend can safely add +1 itself.
 */
export async function handleLastAuthorized(
  ctx: ServiceContext,
  body: unknown,
): Promise<LastAuthorizedResponse> {
  const record = requireRecord(body);
  requireIssuerCuit(record, ctx.taxId);
  const puntoVenta = requirePositiveInt(record, "punto_venta");
  const tipoCbte = requirePositiveInt(record, "tipo_cbte");
  const next = await ctx.wsfe.getNextVoucherNumber({ salesPoint: puntoVenta, voucherType: tipoCbte });
  return { last_authorized: next - 1 };
}

/**
 * Issues one voucher through WSFEv1. Fiscal outcomes (authorized/rejected)
 * are answers, not errors: they come back as 200 with `resultado`. An
 * indeterminate outcome is a 503 `afip_indeterminate` — the backend must
 * reconcile via consult instead of retrying blindly.
 */
export async function handleRequestCae(
  ctx: ServiceContext,
  body: unknown,
): Promise<RequestCaeResponse> {
  const record = requireRecord(body);
  requireIssuerCuit(record, ctx.taxId);
  const mapped = wsfeRequestToIssueInput(record["fe_cae_req"]);
  const outcome = await ctx.wsfe.issue({ data: mapped.data, voucherNumber: mapped.voucherNumber });
  if (outcome.kind === "indeterminate") {
    throw new HttpError(503, { error: "afip_indeterminate", reason: outcome.reason });
  }
  if (outcome.kind === "rejected") {
    return {
      resultado: "R",
      cae: "",
      cae_vto: null,
      observaciones: formatIssues([...outcome.observations, ...outcome.errors]),
    };
  }
  return {
    resultado: "A",
    cae: outcome.cae,
    cae_vto: outcome.caeExpiry ?? null,
    observaciones: formatIssues(outcome.observations),
  };
}

/**
 * Consults one voucher. `not_found` maps to estado `N` (the backend treats it
 * as "never authorized"); a found voucher without a result code is estado `E`
 * (unknown), matching the legacy AFRelay contract.
 */
export async function handleConsult(
  ctx: ServiceContext,
  body: unknown,
): Promise<ConsultResponse> {
  const record = requireRecord(body);
  requireIssuerCuit(record, ctx.taxId);
  const puntoVenta = requirePositiveInt(record, "punto_venta");
  const tipoCbte = requirePositiveInt(record, "tipo_cbte");
  const numero = requirePositiveInt(record, "numero");
  const result = await ctx.wsfe.lookupVoucher({
    salesPoint: puntoVenta,
    voucherType: tipoCbte,
    number: numero,
  });
  if (result.kind === "not_found") {
    return { resultado: "N", cae: null, cae_vto: null, observaciones: [] };
  }
  const voucher = result.voucher;
  return {
    resultado: (voucher.result ?? "E").toUpperCase(),
    cae: voucher.cae ?? null,
    cae_vto: voucher.caeExpiry ?? null,
    observaciones: formatIssues(result.observations),
  };
}