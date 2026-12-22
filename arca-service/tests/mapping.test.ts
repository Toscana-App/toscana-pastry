import { describe, expect, it } from "vitest";
import { HttpError } from "../src/errors.js";
import { wsfeRequestToIssueInput } from "../src/mapping.js";

/** Exact shape produced by backend domain build_fe_cae_request (product invoice). */
function productPayload(): Record<string, unknown> {
  return {
    FeCabReq: { CantReg: 1, PtoVta: 3, CbteTipo: 11 },
    FeDetReq: {
      FECAEDetRequest: [
        {
          Concepto: 1,
          DocTipo: 96,
          DocNro: 20123456786,
          CondicionIVAReceptorId: 1,
          CbteDesde: 42,
          CbteHasta: 42,
          CbteFch: "20261221",
          ImpTotal: 3100.5,
          ImpTotConc: 0,
          ImpNeto: 2562.4,
          ImpOpEx: 0,
          ImpIVA: 538.1,
          ImpTrib: 0,
          MonId: "PES",
          MonCotiz: 1,
        },
      ],
    },
  };
}

describe("wsfeRequestToIssueInput", () => {
  it("maps a product payload field by field, amounts pass through unchanged", () => {
    const mapped = wsfeRequestToIssueInput(productPayload());
    expect(mapped.voucherNumber).toBe(42);
    expect(mapped.data).toMatchObject({
      salesPoint: 3,
      voucherType: 11,
      concept: 1,
      documentType: 96,
      documentNumber: 20123456786,
      receiverVatConditionId: 1,
      voucherDate: "20261221",
      totalAmount: 3100.5,
      nonTaxableAmount: 0,
      netAmount: 2562.4,
      exemptAmount: 0,
      vatAmount: 538.1,
      taxAmount: 0,
      currencyId: "PES",
      exchangeRate: 1,
    });
  });

  it("maps service dates when concept 2 carries them", () => {
    const payload = productPayload();
    const det = (payload.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
    det.Concepto = 2;
    det.FchServDesde = "20261201";
    det.FchServHasta = "20261215";
    det.FchVtoPago = "20261231";
    const mapped = wsfeRequestToIssueInput(payload);
    expect(mapped.data.serviceStartDate).toBe("20261201");
    expect(mapped.data.serviceEndDate).toBe("20261215");
    expect(mapped.data.paymentDueDate).toBe("20261231");
  });

  it("accepts DocNro 0 for final consumer (DocTipo 99)", () => {
    const payload = productPayload();
    const det = (payload.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
    det.DocTipo = 99;
    det.DocNro = 0;
    const mapped = wsfeRequestToIssueInput(payload);
    expect(mapped.data.documentNumber).toBe(0);
  });

  it("accepts dashed dates (YYYY-MM-DD)", () => {
    const payload = productPayload();
    const det = (payload.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
    det.CbteFch = "2026-12-21";
    const mapped = wsfeRequestToIssueInput(payload);
    expect(mapped.data.voucherDate).toBe("2026-12-21");
  });

  it.each([
    ["missing FeCabReq", (p: Record<string, unknown>) => delete p.FeCabReq],
    ["missing FeDetReq", (p: Record<string, unknown>) => delete p.FeDetReq],
    ["empty movements", (p: Record<string, unknown>) => {
      (p.FeDetReq as { FECAEDetRequest: unknown[] }).FECAEDetRequest = [];
    }],
    ["non-positive PtoVta", (p: Record<string, unknown>) => {
      (p.FeCabReq as Record<string, unknown>).PtoVta = 0;
    }],
    ["non-integer CbteTipo", (p: Record<string, unknown>) => {
      (p.FeCabReq as Record<string, unknown>).CbteTipo = "once";
    }],
    ["missing CbteFch", (p: Record<string, unknown>) => {
      const det = (p.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
      delete det.CbteFch;
    }],
    ["bad CbteFch format", (p: Record<string, unknown>) => {
      const det = (p.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
      det.CbteFch = "21/12/2026";
    }],
    ["missing CbteDesde", (p: Record<string, unknown>) => {
      const det = (p.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
      delete det.CbteDesde;
    }],
    ["non-numeric ImpTotal", (p: Record<string, unknown>) => {
      const det = (p.FeDetReq as { FECAEDetRequest: Record<string, unknown>[] }).FECAEDetRequest[0]!;
      det.ImpTotal = "3100.50";
    }],
    ["null payload", null],
  ])(("rejects %s with 400 bad_request"), (_name, mutate) => {
    const payload = mutate === null ? null : (() => {
      const p = productPayload();
      mutate(p);
      return p;
    })();
    expect(() => wsfeRequestToIssueInput(payload)).toThrow(HttpError);
    try {
      wsfeRequestToIssueInput(payload);
    } catch (error) {
      expect(error).toBeInstanceOf(HttpError);
      expect((error as HttpError).status).toBe(400);
      expect((error as HttpError).body["error"]).toBe("bad_request");
    }
  });
});