import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { DocumentDetail } from "./DocumentDetail";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaFileRecord, ArcaInvoice } from "@/modules/arca/types";

const h = vi.hoisted(() => ({
  getFile: vi.fn(),
  listCategories: vi.fn(),
  getInvoice: vi.fn(),
  getTaxLines: vi.fn(),
  processFiles: vi.fn(),
  qrPaste: vi.fn(),
  createInvoiceFromFile: vi.fn(),
  deleteFile: vi.fn(),
  fileUrl: vi.fn(() => "/files/x.pdf"),
  toastCreate: vi.fn(),
  routerPush: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    getFile: h.getFile,
    listCategories: h.listCategories,
    getInvoice: h.getInvoice,
    getTaxLines: h.getTaxLines,
    processFiles: h.processFiles,
    qrPaste: h.qrPaste,
    createInvoiceFromFile: h.createInvoiceFromFile,
    deleteFile: h.deleteFile,
    fileUrl: h.fileUrl,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: () => ({ push: h.routerPush }),
}));

const baseFile: ArcaFileRecord = {
  id: 7,
  originalFilename: "factura-1.pdf",
  filePath: "uploads/factura-1.pdf",
  fileHash: "abc",
  fileType: "pdf",
  status: "processed",
  uploadDate: "2026-12-01T12:00:00Z",
  extractedCuit: "30-12345678-9",
  extractedDate: "2026-11-28",
  extractedTotal: 150000,
  extractedType: 601,
  extractedPointOfSale: 1,
  extractedInvoiceNumber: 42,
  extractionConfidence: 91,
  extractionMethod: "ocr",
};

function setup(file: Partial<ArcaFileRecord> = {}) {
  h.getFile.mockResolvedValue({ ...baseFile, ...file });
  h.listCategories.mockResolvedValue({ items: [{ id: 1, key: "insumos", description: "Insumos", active: true }] });
  h.getInvoice.mockResolvedValue(null);
  h.getTaxLines.mockResolvedValue(null);
  renderWithProviders(<DocumentDetail fileId={7} />);
}

beforeEach(() => {
  vi.clearAllMocks();
  h.processFiles.mockResolvedValue({ success: true, results: [{ fileId: 7, success: true }] });
  h.qrPaste.mockResolvedValue({ success: true, extraction: { confidence: 95, data: {} } });
  h.createInvoiceFromFile.mockResolvedValue({
    success: true,
    invoice: { id: 1, fullInvoiceNumber: "1-00000042", emitterCuit: "30-12345678-9", total: 150000, issueDate: "2026-11-28", filePath: "uploads/factura-1.pdf" },
  });
  h.deleteFile.mockResolvedValue(undefined);
});

describe("DocumentDetail — carga", () => {
  it("muestra el filename y los datos extraídos", async () => {
    setup();
    expect(await screen.findByText("factura-1.pdf")).toBeInTheDocument();
    expect(screen.getByText("30-12345678-9")).toBeInTheDocument();
    expect(screen.getByText(/150\.000,00/)).toBeInTheDocument();
    expect(screen.getByText(/601 · Crédito Fiscal A/)).toBeInTheDocument();
  });

  it("sin extracción muestra el mensaje de vacíos", async () => {
    setup({ extractedCuit: null, extractedTotal: null, extractedInvoiceNumber: null, status: "uploaded" });
    expect(await screen.findByText(/Sin datos extraídos todavía/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Procesar" })).toBeInTheDocument();
  });

  it("con linkedInvoiceId carga la factura y las tax lines", async () => {
    const invoice: ArcaInvoice = {
      id: 5,
      emitterCuit: "30-12345678-9",
      invoiceType: 601,
      pointOfSale: 1,
      invoiceNumber: 42,
      issueDate: "2026-11-28",
      total: 150000,
      currency: "ARS",
      fullInvoiceNumber: "1-00000042",
      createdAt: "2026-12-01T12:00:00Z",
    };
    h.getInvoice.mockResolvedValue(invoice);
    h.getTaxLines.mockResolvedValue({
      success: true,
      invoiceId: 5,
      total: 150000,
      currency: "ARS",
      lines: [{ concept: "VAT", label: "IVA 21%", rate: 21, amount: 25000 }],
      sum: 150000,
      diff: 0,
      complete: true,
    });
    h.getFile.mockResolvedValue({ ...baseFile, linkedInvoiceId: 5 });
    renderWithProviders(<DocumentDetail fileId={7} />);
    expect(await screen.findByText("1-00000042")).toBeInTheDocument();
    expect(screen.getByText("IVA 21%")).toBeInTheDocument();
    expect(h.getTaxLines).toHaveBeenCalledWith(5);
  });

  it("con servicio caído muestra la tarjeta de no-disponible", async () => {
    h.getFile.mockRejectedValue(new ArcaApiError("down", 0, true));
    renderWithProviders(<DocumentDetail fileId={7} />);
    expect(
      await screen.findByText(/Servicio de documentos ARCA no disponible/),
    ).toBeInTheDocument();
  });
});

describe("DocumentDetail — acciones", () => {
  it("Procesar (auto) envía solo fileIds", async () => {
    setup();
    await screen.findByText("factura-1.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Reprocesar" }));
    await waitFor(() => expect(h.processFiles).toHaveBeenCalledWith({ fileIds: [7] }));
  });

  it("Leer QR envía la url pegada", async () => {
    setup();
    await screen.findByText("factura-1.pdf");
    fireEvent.change(screen.getByPlaceholderText(/URL del QR/), {
      target: { value: "https://www.afip.gob.ar/fe/3/1/123456789" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Leer QR" }));
    await waitFor(() =>
      expect(h.qrPaste).toHaveBeenCalledWith(7, {
        qrUrl: "https://www.afip.gob.ar/fe/3/1/123456789",
      }),
    );
  });

  it("Crear factura envía los datos del formulario", async () => {
    setup();
    await screen.findByText("factura-1.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Crear factura" }));
    await waitFor(() =>
      expect(h.createInvoiceFromFile).toHaveBeenCalledWith(7, {
        source: "extraction",
        data: {
          cuit: "30-12345678-9",
          invoiceType: 601,
          pointOfSale: 1,
          invoiceNumber: 42,
          issueDate: "2026-11-28",
          total: 150000,
          currency: "ARS",
        },
      }),
    );
  });

  it("409 al crear factura muestra el mensaje de duplicado", async () => {
    h.createInvoiceFromFile.mockRejectedValue(new ArcaApiError("duplicate", 409));
    setup();
    await screen.findByText("factura-1.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Crear factura" }));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ title: "No se pudo crear", type: "error" }),
      ),
    );
  });

  it("Eliminar redirige a la lista", async () => {
    setup();
    await screen.findByText("factura-1.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Eliminar" }));
    await waitFor(() => expect(h.routerPush).toHaveBeenCalledWith("/admin/arca/documentos"));
  });
});
