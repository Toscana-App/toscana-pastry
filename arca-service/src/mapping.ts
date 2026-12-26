import type { WsfeDateInput, WsfeVoucherInput } from "facturas";
import { HttpError } from "./errors.js";

export interface MappedIssue {
  data: WsfeVoucherInput;
  voucherNumber: number;
}

/** Accepts `YYYYMMDD` and `YYYY-MM-DD` (both are valid `WsfeDateInput`). */
const DATE_PATTERN = /^\d{4}-?\d{2}-?\d{2}$/;

function badRequest(message: string): HttpError {
  return new HttpError(400, { error: "bad_request", message });
}

function requireObject(value: unknown, field: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw badRequest(`field ${field} must be an object`);
  }
  return value as Record<string, unknown>;
}

function requireInt(value: unknown, field: string, min: number): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < min) {
    throw badRequest(`field ${field} must be an integer >= ${String(min)}`);
  }
  return value;
}

function requireAmount(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw badRequest(`field ${field} must be a finite number`);
  }
  return value;
}

function requireString(value: unknown, field: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw badRequest(`field ${field} must be a non-empty string`);
  }
  return value;
}

function requireDate(value: unknown, field: string): WsfeDateInput {
  if (typeof value !== "string" || !DATE_PATTERN.test(value)) {
    throw badRequest(`field ${field} must be a date (YYYYMMDD or YYYY-MM-DD)`);
  }
  return value as WsfeDateInput;
}

function optionalDate(record: Record<string, unknown>, field: string): WsfeDateInput | undefined {
  if (record[field] === undefined) {
    return undefined;
  }
  return requireDate(record[field], field);
}

/**
 * Maps the WSFEv1 `FeCAESolicitar` payload produced by the backend domain
 * (`build_fe_cae_request`) to the SDK low-level issue input.
 *
 * Field mapping is mechanical (rename only): the `wsfe` layer sends amounts to
 * SOAP verbatim, so decimal ARS values pass through unchanged — no unit
 * conversion belongs here.
 */
export function wsfeRequestToIssueInput(payload: unknown): MappedIssue {
  const root = requireObject(payload, "request");
  const cab = requireObject(root["FeCabReq"], "FeCabReq");
  const detRoot = requireObject(root["FeDetReq"], "FeDetReq");
  const movements = detRoot["FECAEDetRequest"];
  if (!Array.isArray(movements) || movements.length === 0) {
    throw badRequest("FeDetReq.FECAEDetRequest must be a non-empty array");
  }
  const det = requireObject(movements[0], "FECAEDetRequest[0]");

  const data: WsfeVoucherInput = {
    salesPoint: requireInt(cab["PtoVta"], "FeCabReq.PtoVta", 1),
    voucherType: requireInt(cab["CbteTipo"], "FeCabReq.CbteTipo", 1),
    concept: requireInt(det["Concepto"], "Concepto", 1),
    documentType: requireInt(det["DocTipo"], "DocTipo", 1),
    // DocNro may be 0 for final consumer (DocTipo 99).
    documentNumber: requireInt(det["DocNro"], "DocNro", 0),
    receiverVatConditionId: requireInt(det["CondicionIVAReceptorId"], "CondicionIVAReceptorId", 1),
    voucherDate: requireDate(det["CbteFch"], "CbteFch"),
    totalAmount: requireAmount(det["ImpTotal"], "ImpTotal"),
    nonTaxableAmount: requireAmount(det["ImpTotConc"], "ImpTotConc"),
    netAmount: requireAmount(det["ImpNeto"], "ImpNeto"),
    exemptAmount: requireAmount(det["ImpOpEx"], "ImpOpEx"),
    taxAmount: requireAmount(det["ImpTrib"], "ImpTrib"),
    vatAmount: requireAmount(det["ImpIVA"], "ImpIVA"),
    currencyId: requireString(det["MonId"], "MonId"),
    exchangeRate: requireAmount(det["MonCotiz"], "MonCotiz"),
  };

  const serviceStartDate = optionalDate(det, "FchServDesde");
  const serviceEndDate = optionalDate(det, "FchServHasta");
  const paymentDueDate = optionalDate(det, "FchVtoPago");
  if (serviceStartDate !== undefined) data.serviceStartDate = serviceStartDate;
  if (serviceEndDate !== undefined) data.serviceEndDate = serviceEndDate;
  if (paymentDueDate !== undefined) data.paymentDueDate = paymentDueDate;

  return { data, voucherNumber: requireInt(det["CbteDesde"], "CbteDesde", 1) };
}