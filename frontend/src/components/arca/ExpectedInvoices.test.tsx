import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ExpectedInvoices } from "./ExpectedInvoices";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaExpectedInvoice } from "@/modules/arca/types-extension";

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))


const h = vi.hoisted(() => ({
  list: vi.fn(),
  batches: vi.fn(),
  batchStats: vi.fn(),
  importExcel: vi.fn(),
  template: vi.fn(),
  toastCreate: vi.fn(),
  createObjectURL: vi.fn(() => "blob:mock"),
  revokeObjectURL: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    listExpectedInvoices: h.list,
    listBatches: h.batches,
    getBatchStats: h.batchStats,
    importExpectedExcel: h.importExcel,
    downloadExpectedTemplate: h.template,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

const inv1: ArcaExpectedInvoice = {
  id: 5,
  cuit: "30-12345678-9",
  emitterName: "Supermercado El Trébol",
  issueDate: "2026-11-28",
  invoiceType: 601,
  pointOfSale: 1,
  invoiceNumber: 42,
  total: 150000,
  status: "pending",
  batchId: 3,
};
const inv2: ArcaExpectedInvoice = {
  id: 6,
  cuit: "30-98765432-1",
  emitterName: "Distribuidora Sur",
  issueDate: "2026-11-30",
  invoiceType: 501,
  pointOfSale: 2,
  invoiceNumber: 7,
  total: 8000,
  status: "matched",
  batchId: 3,
};
const inv3: ArcaExpectedInvoice = {
  id: 9,
  cuit: "30-11111111-2",
  emitterName: null,
  issueDate: "2026-12-01",
  invoiceType: 501,
  pointOfSale: 1,
  invoiceNumber: 10,
  total: 500,
  status: "balanced",
};

const batch3 = {
  id: 3,
  filename: "mis.xlsx",
  totalRows: 30,
  importedRows: 28,
  skippedRows: 2,
  errorRows: 0,
  importDate: "2026-12-28T12:00:00Z",
  notes: null,
};

function setup(over: { invoices?: ArcaExpectedInvoice[]; down?: boolean } = {}) {
  h.list.mockResolvedValue(
    over.invoices === undefined
      ? { success: true, invoices: [inv1, inv2, inv3], total: 3, stats: { pending: 1, matched: 1, balanced: 1 } }
      : { success: true, invoices: over.invoices, total: over.invoices.length, stats: undefined }
  );
  h.batches.mockResolvedValue(over.down ? undefined : { success: true, batches: [batch3] });
  h.batchStats.mockResolvedValue({ success: true, batch: batch3, statusCounts: { pending: 12, matched: 2 } });
  if (over.down) {
    h.list.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.batches.mockRejectedValue(new ArcaApiError("offline", 0, true));
  }
  renderWithProviders(<ExpectedInvoices />);
}

beforeEach(() => {
  vi.clearAllMocks();
  h.importExcel.mockResolvedValue({
    success: true,
    batchId: 4,
    filename: "nuevo.xlsx",
    totalRows: 10,
    imported: 8,
    updated: 1,
    unchanged: 1,
    emittersCreated: 0,
    emittersExisting: 0,
    errors: [],
    withBreakdown: 2,
    periods: [],
  });
  h.template.mockResolvedValue(new Blob(["xlsx"]));
  URL.createObjectURL = h.createObjectURL;
  URL.revokeObjectURL = h.revokeObjectURL;
});

describe("ExpectedInvoices", () => {
  it("carga la lista con emisor, monto es-AR, estado y stats", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    expect(screen.getByText("30-12345678-9")).toBeInTheDocument();
    expect(screen.getByText("1-00000042")).toBeInTheDocument();
    expect(screen.getByText("150.000,00")).toBeInTheDocument();
    const row = screen
      .getAllByRole("row")
      .find((r) => r.textContent?.includes("Supermercado El Trébol"));
    expect(row).toBeDefined();
    expect(within(row!).getByText("Pendiente")).toBeInTheDocument();
    expect(screen.getAllByText("Matcheado").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Balanceado").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/3 total/)).toBeInTheDocument();
    expect(h.list).toHaveBeenCalledWith(
      expect.objectContaining({ limit: expect.any(Number) })
    );
  });

  it("muestra el estado vacío cuando no hay esperadas", async () => {
    setup({ invoices: [] });
    await screen.findByText(/Todavía no hay comprobantes esperados/);
  });

  it("degrada cuando el servicio no está disponible y reintenta", async () => {
    setup({ down: true });
    const retry = await screen.findByText("Servicio de documentos ARCA no disponible");
    expect(retry).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.list).toHaveBeenCalledTimes(2));
  });

  it("filtra por estado vía select", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    fireEvent.change(screen.getByRole("combobox", { name: /Estado/i }), {
      target: { value: "matched" },
    });
    await waitFor(() =>
      expect(h.list).toHaveBeenCalledWith(expect.objectContaining({ status: "matched" }))
    );
  });

  it("filtra por lote al hacer clic en el chip y trae sus stats", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    fireEvent.click(screen.getByRole("button", { name: /Lote N°3/ }));
    await waitFor(() =>
      expect(h.list).toHaveBeenCalledWith(expect.objectContaining({ batchId: 3 }))
    );
    expect(await screen.findByText(/12 pendientes/)).toBeInTheDocument();
  });

  it("filtra en cliente por CUIT, emisor o número", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "30-98765432-1" },
    });
    expect(screen.queryByText("Supermercado El Trébol")).not.toBeInTheDocument();
    expect(screen.getByText("Distribuidora Sur")).toBeInTheDocument();
  });

  it("importa un Excel y notifica el resultado del lote", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["xlsx"], "nuevo.xlsx", { type: "application/zip" });
    fireEvent.change(input, { target: { files: [file] } });
    await waitFor(() => expect(h.importExcel).toHaveBeenCalledWith(file));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Lote importado" })
      )
    );
  });

  it("descarga la plantilla Excel", async () => {
    setup();
    await screen.findByText("Supermercado El Trébol");
    fireEvent.click(screen.getByRole("button", { name: "Descargar plantilla" }));
    await waitFor(() => expect(h.template).toHaveBeenCalled());
    expect(h.createObjectURL).toHaveBeenCalled();
  });
});
