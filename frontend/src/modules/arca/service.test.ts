import { describe, it, expect, vi, afterEach } from "vitest";
import { API_BASE_URL } from "@/lib/api";
import { arcaService } from "./service";

// The admin panel reaches arca-processor only through the backend proxy.
const ARCA = `${API_BASE_URL}/admin/arca`;
import { ArcaApiError } from "./errors";
import { arcaProcessSchema, arcaQrPasteSchema, arcaInvoiceInputSchema, arcaTaxLinesSchema } from "./schema";

// ─── schema ────────────────────────────────────────────────────────────────

describe("arcaProcessSchema", () => {
  it("rechaza sin fileIds", () => {
    expect(arcaProcessSchema.safeParse({ fileIds: [], method: "ocr" }).success).toBe(false);
  });
  it("acepta ids válidos sin método (auto)", () => {
    const r = arcaProcessSchema.safeParse({ fileIds: [1, 2] });
    expect(r.success).toBe(true);
    if (r.success) expect(r.data.method).toBeUndefined();
  });
  it("rechaza método inválido", () => {
    expect(arcaProcessSchema.safeParse({ fileIds: [1], method: "magic" }).success).toBe(false);
  });
});

describe("arcaQrPasteSchema", () => {
  it("rechaza URL inválida", () => {
    expect(arcaQrPasteSchema.safeParse({ qrUrl: "no-es-url" }).success).toBe(false);
  });
  it("acepta URL http(s)", () => {
    expect(
      arcaQrPasteSchema.safeParse({ qrUrl: "https://wswhafip.afip.gob.ar/fe/serviceBuzon/qr?tkn=abc" })
        .success
    ).toBe(true);
  });
});

describe("arcaInvoiceInputSchema", () => {
  it("rechaza CUIT mal formado", () => {
    expect(arcaInvoiceInputSchema.safeParse({ emitterCuit: "123" }).success).toBe(false);
  });
  it("acepta CUIT con y sin guiones", () => {
    expect(arcaInvoiceInputSchema.safeParse({ emitterCuit: "30-12345678-9" }).success).toBe(true);
    expect(arcaInvoiceInputSchema.safeParse({ emitterCuit: "30123456789" }).success).toBe(true);
  });
  it("rechaza total negativo", () => {
    expect(arcaInvoiceInputSchema.safeParse({ total: -1 }).success).toBe(false);
  });
});

describe("arcaTaxLinesSchema", () => {
  it("rechaza monto no positivo", () => {
    expect(
      arcaTaxLinesSchema.safeParse({ lines: [{ concept: "VAT", amount: 0, rate: 21 }] }).success
    ).toBe(false);
  });
  it("acepta líneas válidas", () => {
    const r = arcaTaxLinesSchema.safeParse({
      lines: [
        { concept: "NET_TAXED", amount: 100, rate: 21 },
        { concept: "VAT", amount: 21, rate: 21 },
      ],
    });
    expect(r.success).toBe(true);
  });
});

// ─── service ───────────────────────────────────────────────────────────────

const jsonRes = (status: number, body: unknown): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });

describe("arcaService", () => {
  let fetchSpy: ReturnType<typeof vi.spyOn>;
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("health resuelve el body", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { status: "ok", backend: "hono", version: "0.0.0" })
    );
    const res = await arcaService.health();
    expect(res.status).toBe("ok");
    expect(fetchSpy.mock.calls[0][0]).toBe(`${ARCA}/_hono/health`);
  });

  it("listFiles llama a /files/", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { success: true, stats: { total: 0 }, files: [] })
    );
    const res = await arcaService.listFiles();
    expect(res.files).toEqual([]);
  });

  it("listInvoices aplica filtros", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { success: true, invoices: [] })
    );
    await arcaService.listInvoices({ fileId: 7 });
    expect(fetchSpy.mock.calls[0][0]).toBe(`${ARCA}/invoices/?fileId=7`);
  });

  it("throws ArcaApiError con mensaje del server en 4xx", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(400, { success: false, error: "File not found" })
    );
    await expect(arcaService.getFile(99)).rejects.toMatchObject({
      name: "ArcaApiError",
      status: 400,
      message: "File not found",
    });
  });

  it("incluye el detalle de validación (details) en el mensaje de error", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(400, {
        success: false,
        error: "Validación fallida",
        details: { invoiceId: ["required"], period: ["invalid format"] },
      })
    );
    await expect(arcaService.getFile(99)).rejects.toMatchObject({
      name: "ArcaApiError",
      status: 400,
      message: "Validación fallida (invoiceId: required; period: invalid format)",
    });
  });

  it("throws ArcaApiError unavailable si el servicio no responde", async () => {
    fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("fetch failed"));
    const err = await arcaService.health().catch((e) => e);
    expect(err).toBeInstanceOf(ArcaApiError);
    expect((err as ArcaApiError).unavailable).toBe(true);
  });

  it("uploadFiles arma un FormData con campo files", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { success: true, uploadedFiles: [], errors: [] })
    );
    const file = new File(["x"], "f.pdf", { type: "application/pdf" });
    await arcaService.uploadFiles([file]);
    const [url, init] = fetchSpy.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${ARCA}/invoices/upload`);
    const form = init.body as FormData;
    expect(form.getAll("files").length).toBe(1);
  });

  it("calls the backend proxy with the session cookie and never sends an ARCA token", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { success: true, stats: { total: 0 }, files: [] })
    );
    await arcaService.listFiles();
    const [url, init] = fetchSpy.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${ARCA}/files/`);
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).has("authorization")).toBe(false);
  });

  it("uploadFiles goes through the proxy with the session cookie", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(200, { success: true, uploadedFiles: [], errors: [] })
    );
    await arcaService.uploadFiles([new File(["x"], "f.pdf", { type: "application/pdf" })]);
    const [, init] = fetchSpy.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).has("authorization")).toBe(false);
  });

  it("reads the backend detail and marks a 503 from the proxy as unavailable", async () => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonRes(503, {
        code: "arca_unavailable",
        detail: "El servicio de documentos ARCA no está disponible.",
      })
    );
    const err = await arcaService.health().catch((e) => e);
    expect(err).toBeInstanceOf(ArcaApiError);
    expect((err as ArcaApiError).status).toBe(503);
    expect((err as ArcaApiError).unavailable).toBe(true);
    expect((err as ArcaApiError).message).toBe(
      "El servicio de documentos ARCA no está disponible."
    );
  });

  it("file URLs point at the backend proxy", () => {
    expect(arcaService.fileUrl("2026/11/f.pdf")).toBe(`${ARCA}/files/2026%2F11%2Ff.pdf`);
    expect(arcaService.comprobanteFileUrl("factura", 12)).toBe(
      `${ARCA}/comprobantes/factura:12/file`
    );
  });

  it("comprobanteFileUrl arma la ruta factura:N", () => {
    expect(arcaService.comprobanteFileUrl("factura", 12)).toContain("/comprobantes/factura:12/file");
  });
});
