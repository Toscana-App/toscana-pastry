import { describe, expect, it, vi } from "vitest";
import { ArcaConfigurationError, type WsfeAuthorizationOutcome, type WsfeVoucherLookupResult } from "facturas";
import { HttpError } from "../src/errors.js";
import { handleConsult, handleLastAuthorized, handleRequestCae } from "../src/handlers.js";
import type { ServiceContext, WsfeLike } from "../src/types.js";

const TAX_ID = "27399672975";

function context(wsfe: WsfeLike): ServiceContext {
  return { wsfe, taxId: TAX_ID, logger: { info: () => undefined, warn: () => undefined, error: () => undefined } };
}

function fakeWsfe(): WsfeLike {
  return {
    issue: vi.fn(),
    getNextVoucherNumber: vi.fn(),
    lookupVoucher: vi.fn(),
  };
}

function authorizedOutcome(overrides: Record<string, unknown> = {}): WsfeAuthorizationOutcome {
  return {
    kind: "authorized",
    service: "wsfe",
    operation: "FECAESolicitar",
    result: "A",
    errors: [],
    observations: [],
    cae: "72345678901234",
    caeExpiry: "20270105",
    voucherNumber: 42,
    ...overrides,
  } as unknown as WsfeAuthorizationOutcome;
}

function rejectedOutcome(overrides: Record<string, unknown> = {}): WsfeAuthorizationOutcome {
  return {
    kind: "rejected",
    service: "wsfe",
    operation: "FECAESolicitar",
    result: "R",
    errors: [],
    observations: [{ service: "wsfe", operation: "FECAESolicitar", source: "observation", category: "obs", code: "10015", message: "Fecha fuera de ventana" }],
    ...overrides,
  } as unknown as WsfeAuthorizationOutcome;
}

function indeterminateOutcome(reason = "soap_fault"): WsfeAuthorizationOutcome {
  return {
    kind: "indeterminate",
    service: "wsfe",
    operation: "FECAESolicitar",
    reason,
    errors: [],
    observations: [],
  } as unknown as WsfeAuthorizationOutcome;
}

function foundLookup(overrides: Record<string, unknown> = {}): WsfeVoucherLookupResult {
  return {
    kind: "found",
    service: "wsfe",
    operation: "FECompConsultar",
    voucher: { voucherNumber: 42, result: "A", cae: "72345678901234", caeExpiry: "20270105" },
    observations: [],
    ...overrides,
  } as unknown as WsfeVoucherLookupResult;
}

function notFoundLookup(): WsfeVoucherLookupResult {
  return {
    kind: "not_found",
    service: "wsfe",
    operation: "FECompConsultar",
    errors: [],
    observations: [],
  } as unknown as WsfeVoucherLookupResult;
}

function validRequest(): Record<string, unknown> {
  return {
    cuit: TAX_ID,
    fe_cae_req: {
      FeCabReq: { CantReg: 1, PtoVta: 3, CbteTipo: 11 },
      FeDetReq: {
        FECAEDetRequest: [
          {
            Concepto: 1, DocTipo: 96, DocNro: 20123456786, CondicionIVAReceptorId: 1,
            CbteDesde: 42, CbteHasta: 42, CbteFch: "20261221",
            ImpTotal: 3100.5, ImpTotConc: 0, ImpNeto: 2562.4, ImpOpEx: 0, ImpIVA: 538.1, ImpTrib: 0,
            MonId: "PES", MonCotiz: 1,
          },
        ],
      },
    },
  };
}

describe("handleLastAuthorized", () => {
  it("returns ARCA's last authorized number (SDK next minus one) and passes coordinates", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.getNextVoucherNumber).mockResolvedValue(7);
    const result = await handleLastAuthorized(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11 });
    expect(result).toEqual({ last_authorized: 6 });
    expect(wsfe.getNextVoucherNumber).toHaveBeenCalledWith({ salesPoint: 3, voucherType: 11 });
  });

  it("returns 0 when nothing was authorized yet (next=1)", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.getNextVoucherNumber).mockResolvedValue(1);
    const result = await handleLastAuthorized(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11 });
    expect(result).toEqual({ last_authorized: 0 });
  });

  it("rejects a cuit that does not match the configured issuer", async () => {
    const wsfe = fakeWsfe();
    await expect(
      handleLastAuthorized(context(wsfe), { cuit: "20111111112", punto_venta: 3, tipo_cbte: 11 }),
    ).rejects.toMatchObject({ status: 409, body: { error: "cuit_mismatch" } });
    expect(wsfe.getNextVoucherNumber).not.toHaveBeenCalled();
  });

  it("rejects missing coordinates with 400", async () => {
    const wsfe = fakeWsfe();
    await expect(handleLastAuthorized(context(wsfe), { cuit: TAX_ID })).rejects.toMatchObject({ status: 400 });
  });
});

describe("handleRequestCae", () => {
  it("maps an authorized outcome to resultado A with CAE and expiry", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.issue).mockResolvedValue(authorizedOutcome());
    const result = await handleRequestCae(context(wsfe), validRequest());
    expect(result).toEqual({
      resultado: "A",
      cae: "72345678901234",
      cae_vto: "20270105",
      observaciones: [],
    });
    const issueInput = vi.mocked(wsfe.issue).mock.calls[0]![0];
    expect(issueInput.voucherNumber).toBe(42);
    expect(issueInput.data).toMatchObject({ salesPoint: 3, voucherType: 11, totalAmount: 3100.5 });
  });

  it("maps a rejected outcome to resultado R with formatted observations", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.issue).mockResolvedValue(rejectedOutcome());
    const result = await handleRequestCae(context(wsfe), validRequest());
    expect(result).toEqual({ resultado: "R", cae: "", cae_vto: null, observaciones: ["10015: Fecha fuera de ventana"] });
  });

  it("throws 503 afip_indeterminate for an indeterminate outcome (backend reconciles via consult)", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.issue).mockResolvedValue(indeterminateOutcome("transport_error"));
    await expect(handleRequestCae(context(wsfe), validRequest())).rejects.toMatchObject({
      status: 503,
      body: { error: "afip_indeterminate", reason: "transport_error" },
    });
  });

  it("rejects a cuit mismatch with 409 before calling ARCA", async () => {
    const wsfe = fakeWsfe();
    const body = { ...validRequest(), cuit: "20111111112" };
    await expect(handleRequestCae(context(wsfe), body)).rejects.toMatchObject({ status: 409 });
    expect(wsfe.issue).not.toHaveBeenCalled();
  });

  it("rejects a malformed WSFEv1 payload with 400", async () => {
    const wsfe = fakeWsfe();
    await expect(handleRequestCae(context(wsfe), { cuit: TAX_ID, fe_cae_req: { nope: true } })).rejects.toMatchObject({
      status: 400,
      body: { error: "bad_request" },
    });
    expect(wsfe.issue).not.toHaveBeenCalled();
  });
});

describe("handleConsult", () => {
  it("maps a found voucher to resultado/cae/cae_vto", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.lookupVoucher).mockResolvedValue(foundLookup());
    const result = await handleConsult(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11, numero: 42 });
    expect(result).toEqual({ resultado: "A", cae: "72345678901234", cae_vto: "20270105", observaciones: [] });
    expect(wsfe.lookupVoucher).toHaveBeenCalledWith({ salesPoint: 3, voucherType: 11, number: 42 });
  });

  it("falls back to resultado E when a found voucher carries no result", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.lookupVoucher).mockResolvedValue(foundLookup({ voucher: { voucherNumber: 42 } }));
    const result = await handleConsult(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11, numero: 42 });
    expect(result.resultado).toBe("E");
  });

  it("maps not_found to resultado N", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.lookupVoucher).mockResolvedValue(notFoundLookup());
    const result = await handleConsult(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11, numero: 42 });
    expect(result).toEqual({ resultado: "N", cae: null, cae_vto: null, observaciones: [] });
  });

  it("rejects a cuit mismatch with 409", async () => {
    const wsfe = fakeWsfe();
    await expect(
      handleConsult(context(wsfe), { cuit: "20111111112", punto_venta: 3, tipo_cbte: 11, numero: 42 }),
    ).rejects.toMatchObject({ status: 409 });
  });
});

describe("issuer CUIT not configured (ARCA_TAX_ID empty)", () => {
  function contextWithoutTaxId(wsfe: WsfeLike): ServiceContext {
    return { ...context(wsfe), taxId: "" };
  }

  it.each([
    ["last-authorized", (ctx: ServiceContext) => handleLastAuthorized(ctx, { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11 })],
    ["request-cae", (ctx: ServiceContext) => handleRequestCae(ctx, validRequest())],
    ["consult", (ctx: ServiceContext) => handleConsult(ctx, { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11, numero: 42 })],
  ])("%s answers 503 afip_credential_missing instead of 409 cuit_mismatch", async (_route, call) => {
    const wsfe = fakeWsfe();
    await expect(call(contextWithoutTaxId(wsfe))).rejects.toMatchObject({
      status: 503,
      body: { error: "afip_credential_missing", detail: "arca_tax_id_missing" },
    });
    expect(wsfe.issue).not.toHaveBeenCalled();
    expect(wsfe.getNextVoucherNumber).not.toHaveBeenCalled();
    expect(wsfe.lookupVoucher).not.toHaveBeenCalled();
  });
});

describe("error contract passthrough", () => {
  it("propagates SDK configuration errors untouched for the server mapper", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.getNextVoucherNumber).mockRejectedValue(new ArcaConfigurationError("missing certificate"));
    await expect(handleLastAuthorized(context(wsfe), { cuit: TAX_ID, punto_venta: 3, tipo_cbte: 11 })).rejects.toBeInstanceOf(ArcaConfigurationError);
  });

  it("HttpError carries status and body", () => {
    const error = new HttpError(418, { error: "teapot" });
    expect(error.status).toBe(418);
    expect(error.body).toEqual({ error: "teapot" });
  });
});