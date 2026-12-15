import { describe, it, expect, vi, afterAll, afterEach } from "vitest";
import { arcaService } from "./service";
import {
  arcaExpectedPatchSchema,
  arcaMatchFromExpectedSchema,
  arcaEmitterInputSchema,
  arcaEmitterUpdateSchema,
  arcaTaxBreakdownFingerprintSchema,
  arcaCompleteFromArcaSchema,
  arcaBalanceAddSchema,
} from "./schema-extension";

const jsonRes = (status: number, body: unknown): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });

vi.stubEnv("NEXT_PUBLIC_ARCA_URL", "http://127.0.0.1:8200/api");
vi.stubEnv("NEXT_PUBLIC_ARCA_TOKEN", "");
afterAll(() => vi.unstubAllEnvs());
afterEach(() => vi.restoreAllMocks());

describe("schemas de extensión", () => {
  it("expectedPatch exige al menos un campo", () => {
    expect(arcaExpectedPatchSchema.safeParse({}).success).toBe(false);
    expect(arcaExpectedPatchSchema.safeParse({ notes: "ok" }).success).toBe(true);
  });

  it("matchFromExpected exige fileId", () => {
    expect(arcaMatchFromExpectedSchema.safeParse({}).success).toBe(false);
    expect(arcaMatchFromExpectedSchema.safeParse({ fileId: 3 }).success).toBe(true);
  });

  it("emitterInput valida CUIT", () => {
    expect(arcaEmitterInputSchema.safeParse({ cuit: "abc" }).success).toBe(false);
    expect(arcaEmitterInputSchema.safeParse({ cuit: "30-12345678-9", nombre: "X" }).success).toBe(
      true
    );
  });

  it("emitterUpdate exige al menos un campo y acepta active=false", () => {
    expect(arcaEmitterUpdateSchema.safeParse({}).success).toBe(false);
    expect(arcaEmitterUpdateSchema.safeParse({ active: false }).success).toBe(true);
    expect(
      arcaEmitterUpdateSchema.safeParse({ name: "X", aliases: ["a", "b"] }).success
    ).toBe(true);
    expect(arcaEmitterUpdateSchema.safeParse({ aliases: "a,b" }).success).toBe(false);
  });

  it("taxBreakdownFingerprint exige la huella", () => {
    expect(arcaTaxBreakdownFingerprintSchema.safeParse({}).success).toBe(false);
    expect(arcaTaxBreakdownFingerprintSchema.safeParse({ arcaFingerprint: "" }).success).toBe(
      false
    );
    expect(arcaTaxBreakdownFingerprintSchema.safeParse({ arcaFingerprint: "fp" }).success).toBe(
      true
    );
  });

  it("completeFromArca exige al menos un id", () => {
    expect(arcaCompleteFromArcaSchema.safeParse({ invoiceIds: [] }).success).toBe(false);
    expect(arcaCompleteFromArcaSchema.safeParse({ invoiceIds: [1] }).success).toBe(true);
  });

  it("balanceAdd exige expectedId positivo", () => {
    expect(arcaBalanceAddSchema.safeParse({ expectedId: 0 }).success).toBe(false);
  });
});

describe("arcaService — extensión", () => {
  it("listExpectedInvoices arma filtros", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, invoices: [], total: 0 }));
    await arcaService.listExpectedInvoices({ status: ["pending", "matched"], cuit: "30123456789" });
    const url = spy.mock.calls.at(-1)![0] as string;
    expect(url).toContain("/expected-invoices/?status=pending%2Cmatched");
    expect(url).toContain("cuit=30123456789");
  });

  it("listEmitters aplica query", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { count: 0, emitters: [] }));
    await arcaService.listEmitters({ q: "coca" });
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/emisores/?q=coca");
  });

  it("getConsistency usa la ruta reconciliation", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, divergences: [] }));
    const res = await arcaService.getConsistency(5);
    expect(res.divergences).toEqual([]);
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/reconciliation/consistency/5");
  });

  it("listTaxBreakdownReconciliation pasa el periodo", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, { success: true, period: "month", counts: {}, items: [] })
      );
    await arcaService.listTaxBreakdownReconciliation("month");
    expect(spy.mock.calls.at(-1)![0]).toBe(
      "http://127.0.0.1:8200/api/reconciliation/tax-breakdown?period=month"
    );
  });

  it("matchFromExpected valida y llama a la ruta", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(201, { success: true, invoice: { id: 42 } }));
    const res = await arcaService.matchFromExpected(9, { fileId: 7 });
    expect(res.invoice.id).toBe(42);
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/expected-invoices/9/match");
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ fileId: 7 });
  });

  it("importExpectedExcel envía FormData con campo file", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, batchId: 1 }));
    const f = new File(["x"], "mis-comprobantes.xlsx", { type: "application/zip" });
    await arcaService.importExpectedExcel(f);
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/expected-invoices/import");
    expect(((call[1] as RequestInit).body as FormData).getAll("file").length).toBe(1);
  });

  it("listIssuedInvoices arma range", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, count: 0, invoices: [] }));
    await arcaService.listIssuedInvoices({ from: "2026-12-01", to: "2026-12-31" });
    const url = spy.mock.calls.at(-1)![0] as string;
    expect(url).toContain("from=2026-12-01");
    expect(url).toContain("to=2026-12-31");
  });

  it("listCategories llama a /categories/", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { items: [] }));
    await arcaService.listCategories();
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/categories/");
  });

  it("createInvoiceFromFile POSTea a /from-file/:id", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, invoice: { id: 1 } }));
    await arcaService.createInvoiceFromFile(9, {
      source: "extraction",
      data: {
        cuit: "30-12345678-9",
        invoiceType: 601,
        pointOfSale: 1,
        invoiceNumber: 42,
        issueDate: "2026-12-01",
        total: 100,
      },
    });
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/invoices/from-file/9");
    expect((call[1] as RequestInit).method).toBe("POST");
  });

  it("qrPaste POSTea a /qr-paste/:id", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, extraction: { confidence: 90, data: {} } }));
    await arcaService.qrPaste(9, { qrUrl: "https://www.afip.gob.ar/fe/3/1/x" });
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/invoices/qr-paste/9");
  });
});

describe("arcaService — esperadas: contrato real del servidor (respuestas envueltas)", () => {
  const fullInvoice = {
    id: 5,
    cuit: "30-12345678-9",
    emitterName: "Supermercado El Trébol",
    issueDate: "2026-11-28",
    invoiceType: 601,
    pointOfSale: 1,
    invoiceNumber: 42,
    total: 150000,
    status: "pending" as const,
  };

  it("getExpectedInvoice des-envuelve {success, invoice}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, invoice: fullInvoice }));
    const res = await arcaService.getExpectedInvoice(5);
    expect(res.id).toBe(5);
    expect((res as { success?: boolean }).success).toBeUndefined();
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/expected-invoices/5");
  });

  it("updateExpectedInvoice des-envuelve {success, invoice}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, invoice: { ...fullInvoice, total: 200 } }));
    const res = await arcaService.updateExpectedInvoice(5, { total: 200 });
    expect(res.total).toBe(200);
    expect((res as { success?: boolean }).success).toBeUndefined();
  });

  it("getBalanceGroup des-envuelve {group} y permite null", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { group: null }));
    const res = await arcaService.getBalanceGroup(5);
    expect(res).toBeNull();
  });

  it("addBalanceMember devuelve {group, warnings}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, {
          success: true,
          group: { principalId: 5, members: [], total: 0, isBalanced: true },
          warnings: ["Los CUITs no coinciden"],
        })
      );
    const res = await arcaService.addBalanceMember(5, 6);
    expect(res.group.principalId).toBe(5);
    expect(res.warnings).toEqual(["Los CUITs no coinciden"]);
  });

  it("setBalancePrincipal devuelve {success, group}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, { success: true, group: { principalId: 6, members: [], total: 0, isBalanced: true } })
      );
    const res = await arcaService.setBalancePrincipal(5, 6);
    expect(res.group.principalId).toBe(6);
    const call = spy.mock.calls.at(-1)!;
    expect((call[1] as RequestInit).method).toBe("PATCH");
  });

  it("removeBalanceMember devuelve {success, message}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, message: "Invoice 6 removido del grupo de balance." }));
    const res = await arcaService.removeBalanceMember(5, 6);
    expect(res.message).toContain("removido");
  });

  it("dissolveBalanceGroup DELETE /expected-invoices/:id/balance", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, message: "Grupo disuelto. 3 invoice(s) liberados." }));
    const res = await arcaService.dissolveBalanceGroup(5);
    expect(res.message).toContain("disuelto");
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/expected-invoices/5/balance");
    expect((call[1] as RequestInit).method).toBe("DELETE");
  });

  it("matchFromExpected devuelve la factura completa creada", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(201, { success: true, invoice: fullInvoice }));
    const res = await arcaService.matchFromExpected(9, { fileId: 7 });
    expect(res.invoice).toMatchObject({ id: 5, cuit: "30-12345678-9" });
  });

  it("listBatches devuelve {success, batches}", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, {
          success: true,
          batches: [
            { id: 3, filename: "mis.xlsx", totalRows: 10, importedRows: 9, skippedRows: 1, errorRows: 0, importDate: "2026-12-14", notes: null },
          ],
        })
      );
    const res = await arcaService.listBatches();
    expect(res.batches[0]).toMatchObject({ id: 3, importedRows: 9 });
  });

  it("getBatchStats POSTea la acción getBatchStats", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, {
          success: true,
          batch: { id: 3, filename: "f.xlsx", totalRows: 10, importedRows: 9, skippedRows: 1, errorRows: 0, importDate: null, notes: null },
          statusCounts: { pending: 4, matched: 1, balanced: 0 },
        })
      );
    const res = await arcaService.getBatchStats(3);
    expect(res.statusCounts.pending).toBe(4);
    expect(JSON.parse((spy.mock.calls.at(-1)![1] as RequestInit).body as string)).toEqual({
      action: "getBatchStats",
      batchId: 3,
    });
  });

  it("searchExpectedInvoices GET /search con parámetros parciales", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, candidates: [] }));
    await arcaService.searchExpectedInvoices({ cuit: "30123456789", total: 150000, limit: 5 });
    const url = spy.mock.calls.at(-1)![0] as string;
    expect(url).toContain("/expected-invoices/search");
    expect(url).toContain("cuit=30123456789");
    expect(url).toContain("total=150000");
    expect(url).toContain("limit=5");
  });

  it("importExpectedExcel devuelve el resultado tipado del lote", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, {
          success: true,
          batchId: 3,
          filename: "mis.xlsx",
          totalRows: 10,
          imported: 9,
          updated: 0,
          unchanged: 1,
          emittersCreated: 2,
          emittersExisting: 1,
          errors: [],
        })
      );
    const f = new File(["x"], "mis.xlsx", { type: "application/zip" });
    const res = await arcaService.importExpectedExcel(f);
    // Union: layout "Mis Comprobantes" tiene batchId; "Emitidos" no.
    expect("batchId" in res).toBe(true);
    if ("batchId" in res) {
      expect(res.batchId).toBe(3);
      expect(res.imported).toBe(9);
    }
  });

  // ── Reconciliación de desglose (contrato real) ───────────────────────────

  it("normalizeTaxBreakdown envía la huella de ARCA", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, item: { invoiceId: 123 } }));
    const res = await arcaService.normalizeTaxBreakdown(123, "fp-abc");
    expect(res.item.invoiceId).toBe(123);
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/reconciliation/tax-breakdown/123/normalize");
    expect(call[1]?.method).toBe("POST");
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({
      arcaFingerprint: "fp-abc",
    });
  });

  it("getTaxBreakdownInvoice devuelve el item del período", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, item: { invoiceId: 7, status: "ok" } }));
    const res = await arcaService.getTaxBreakdownInvoice(7);
    expect(res.item.status).toBe("ok");
    expect(spy.mock.calls.at(-1)![0]).toBe(
      "http://127.0.0.1:8200/api/reconciliation/tax-breakdown/7"
    );
  });

  it("completeTaxBreakdown envía los ids y devuelve aplicado/saltados", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, { success: true, applied: [1], skipped: [{ invoiceId: 2, status: "ok", reason: "matches_arca" }] })
      );
    const res = await arcaService.completeTaxBreakdown([1, 2]);
    expect(res.applied).toEqual([1]);
    expect(res.skipped[0].reason).toBe("matches_arca");
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/reconciliation/tax-breakdown/complete");
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ invoiceIds: [1, 2] });
  });

  it("acknowledgeTaxBreakdown envía huella y nota", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, item: { invoiceId: 123 } }));
    await arcaService.acknowledgeTaxBreakdown(123, "fp-x", "nota");
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/reconciliation/tax-breakdown/123/ack");
    expect(call[1]?.method).toBe("PUT");
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({
      arcaFingerprint: "fp-x",
      note: "nota",
    });
  });

  it("removeTaxBreakdownAck hace DELETE sin body", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, item: { invoiceId: 123 } }));
    const res = await arcaService.removeTaxBreakdownAck(123);
    expect(res.item.invoiceId).toBe(123);
    const call = spy.mock.calls.at(-1)!;
    expect(call[1]?.method).toBe("DELETE");
    expect(call[1]?.body).toBeUndefined();
  });

  // ── Emisores (contrato real) ─────────────────────────────────────────────

  it("createEmitter llama a POST /emisores/", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(201, { emitter: { cuit: "30123456789", name: "Coca", aliases: [], active: true } })
      );
    const res = await arcaService.createEmitter({ cuit: "30123456789", nombre: "Coca" });
    expect(res.emitter.name).toBe("Coca");
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/emisores/");
    expect(call[1]?.method).toBe("POST");
  });

  it("updateEmitter llama a PATCH con el shape real (name/aliases[])", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, { success: true, message: "ok", emitter: { cuit: "30123456789", name: "Coca" } })
      );
    await arcaService.updateEmitter("30-12345678-9", { name: "Coca", aliases: ["Coca-Cola"] });
    const call = spy.mock.calls.at(-1)!;
    expect(call[0]).toBe("http://127.0.0.1:8200/api/emisores/30-12345678-9");
    expect(call[1]?.method).toBe("PATCH");
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({
      name: "Coca",
      aliases: ["Coca-Cola"],
    });
  });

  it("getEmitter usa el CUIT en la ruta", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        jsonRes(200, {
          emitter: { cuit: "30123456789", name: "Coca" },
          stats: { totalInvoices: 4, totalFacturas: 2, totalExpected: 1, totalFiles: 3 },
        })
      );
    const res = await arcaService.getEmitter("30-12345678-9");
    expect(res.emitter.name).toBe("Coca");
    expect(res.stats.totalInvoices).toBe(4);
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/emisores/30-12345678-9");
  });

  it("deleteEmitter hace DELETE por CUIT", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonRes(200, { success: true, message: "ok" }));
    await arcaService.deleteEmitter("30-12345678-9");
    expect(spy.mock.calls.at(-1)![0]).toBe("http://127.0.0.1:8200/api/emisores/30-12345678-9");
    expect(spy.mock.calls.at(-1)![1]?.method).toBe("DELETE");
  });
});
