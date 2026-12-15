import { describe, it, expect, vi, afterAll, afterEach } from "vitest";
import { arcaService } from "./service";
import {
  arcaExpectedPatchSchema,
  arcaMatchFromExpectedSchema,
  arcaEmitterInputSchema,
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
