import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { InvoiceDetail } from "./InvoiceDetail";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaInvoice } from "@/modules/arca/types";

const h = vi.hoisted(() => ({
  get: vi.fn(),
  taxLines: vi.fn(),
  saveTaxLines: vi.fn(),
  consistency: vi.fn(),
  ack: vi.fn(),
  unack: vi.fn(),
  copyCat: vi.fn(),
  categories: vi.fn(),
  del: vi.fn(),
  toastCreate: vi.fn(),
  routerPush: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    getInvoice: h.get,
    getTaxLines: h.taxLines,
    saveTaxLines: h.saveTaxLines,
    getConsistency: h.consistency,
    acknowledgeConsistency: h.ack,
    removeConsistencyAck: h.unack,
    copyConsistencyCategory: h.copyCat,
    listCategories: h.categories,
    deleteInvoice: h.del,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

const invoice: ArcaInvoice = {
  id: 11,
  emitterCuit: "30-12345678-9",
  issueDate: "2026-11-28",
  invoiceType: 601,
  pointOfSale: 1,
  invoiceNumber: 42,
  fullInvoiceNumber: "1-00000042",
  total: 150000,
  currency: "ARS",
  fileId: 7,
  expectedInvoiceId: 5,
  categoryId: 1,
  createdAt: "2026-12-01T12:00:00Z",
};

const taxLines = {
  success: true,
  invoiceId: 11,
  total: 150000,
  currency: "ARS",
  lines: [
    { concept: "NET_TAXED", rate: null, amount: 129752, label: null },
    { concept: "VAT", rate: 21, amount: 20248, label: "IVA 21%" },
  ],
  sum: 150000,
  diff: 0,
  complete: true,
};

const div1 = {
  field: "total",
  source: "expected",
  kind: "different",
  invoiceValue: 150000,
  sourceValue: 149000,
  acked: false,
  note: null,
};

function setup(over: { down?: boolean; notFound?: boolean; divergences?: unknown[] } = {}) {
  h.get.mockResolvedValue(invoice);
  h.taxLines.mockResolvedValue(taxLines);
  h.saveTaxLines.mockImplementation(
    async (id: number, input: { lines: unknown[] }) => ({ ...taxLines, lines: input.lines, complete: true })
  );
  h.consistency.mockResolvedValue({
    success: true,
    divergences: over.divergences ?? [],
  });
  h.ack.mockResolvedValue({
    success: true,
    divergences: [{ ...div1, acked: true }],
  });
  h.unack.mockResolvedValue({
    success: true,
    divergences: [{ ...div1, acked: false, note: null }],
  });
  h.copyCat.mockResolvedValue({ success: true, divergences: [] });
  h.categories.mockResolvedValue({
    items: [
      { id: 1, key: "insumos", description: "Insumos", active: true },
      { id: 3, key: "servicios", description: "Servicios", active: true },
    ],
  });
  h.del.mockResolvedValue(undefined);
  if (over.down) {
    h.get.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.taxLines.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.consistency.mockRejectedValue(new ArcaApiError("offline", 0, true));
  }
  if (over.notFound) {
    h.get.mockRejectedValue(new ArcaApiError("Invoice no encontrada", 404));
  }
  renderWithProviders(<InvoiceDetail invoiceId={11} />);
}

beforeEach(() => vi.clearAllMocks());

describe("InvoiceDetail", () => {
  it("carga la factura con datos, tax lines y links de origen", async () => {
    setup();
    expect(await screen.findByText("30-12345678-9")).toBeInTheDocument();
    expect(screen.getByText(/1-00000042/)).toBeInTheDocument();
    expect(screen.getByText("150.000,00")).toBeInTheDocument();
    expect(screen.getAllByText("NET_TAXED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("IVA 21%")).toBeInTheDocument();
    const docLink = screen.getByRole("link", { name: /Documento original/i });
    expect(docLink).toHaveAttribute("href", "/admin/arca/documentos/7");
    const expLink = screen.getByRole("link", { name: /Esperada origen/i });
    expect(expLink).toHaveAttribute("href", "/admin/arca/esperadas/5");
  });

  it("degrada cuando el servicio no está disponible", async () => {
    setup({ down: true });
    expect(await screen.findByText("Servicio de documentos ARCA no disponible")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.get).toHaveBeenCalledTimes(2));
  });

  it("muestra el error cuando la factura no existe", async () => {
    setup({ notFound: true });
    expect(await screen.findByText(/no fue encontrada/i)).toBeInTheDocument();
  });

  it("agrega una línea de impuesto y guarda el desglose", async () => {
    setup();
    await screen.findByText("IVA 21%");
    fireEvent.change(screen.getByRole("combobox", { name: /Concepto/i }), {
      target: { value: "OTHER_TAXES" },
    });
    fireEvent.change(screen.getByRole("spinbutton", { name: /Monto de la línea/i }), {
      target: { value: "1234" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Agregar línea" }));
    expect(screen.getAllByText("OTHER_TAXES").length).toBeGreaterThanOrEqual(2);
    fireEvent.click(screen.getByRole("button", { name: "Guardar desglose" }));
    await waitFor(() =>
      expect(h.saveTaxLines).toHaveBeenCalledWith(
        11,
        expect.objectContaining({
          lines: expect.arrayContaining([
            expect.objectContaining({ concept: "OTHER_TAXES", amount: 1234 }),
          ]),
        })
      )
    );
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Desglose guardado" })
      )
    );
  });

  it("muestra sin divergencias", async () => {
    setup();
    expect(await screen.findByText(/Sin divergencias/i)).toBeInTheDocument();
  });

  it("muestra una divergencia y la reconoce", async () => {
    setup({ divergences: [div1] });
    expect(await screen.findByText("149.000,00")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reconocer" }));
    await waitFor(() =>
      expect(h.ack).toHaveBeenCalledWith(11, { field: "total", source: "expected" })
    );
  });

  it("quita el reconocimiento de una diferencia aceptada", async () => {
    setup({ divergences: [{ ...div1, acked: true, note: "ok" }] });
    await screen.findByText("149.000,00");
    fireEvent.click(screen.getByRole("button", { name: "Quitar reconocimiento" }));
    await waitFor(() =>
      expect(h.unack).toHaveBeenCalledWith(11, { field: "total", source: "expected" })
    );
  });

  it("copia la categoría de la factura a la esperada", async () => {
    setup();
    await screen.findByText("IVA 21%");
    fireEvent.click(screen.getByRole("button", { name: "Copiar categoría a esperada" }));
    await waitFor(() => expect(h.copyCat).toHaveBeenCalledWith(11, "expected"));
  });

  it("copia la categoría de la factura al archivo", async () => {
    setup();
    await screen.findByText("IVA 21%");
    fireEvent.click(screen.getByRole("button", { name: "Copiar categoría a archivo" }));
    await waitFor(() => expect(h.copyCat).toHaveBeenCalledWith(11, "file"));
  });
});
