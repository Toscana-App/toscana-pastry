import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { Reconciliation } from "./Reconciliation";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaTaxReconciliationItem } from "@/modules/arca/types-extension";

const h = vi.hoisted(() => ({
  list: vi.fn(),
  complete: vi.fn(),
  get: vi.fn(),
  normalize: vi.fn(),
  ack: vi.fn(),
  unack: vi.fn(),
  toast: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    listTaxBreakdownReconciliation: h.list,
    completeTaxBreakdown: h.complete,
    getTaxBreakdownInvoice: h.get,
    normalizeTaxBreakdown: h.normalize,
    acknowledgeTaxBreakdown: h.ack,
    removeTaxBreakdownAck: h.unack,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toast },
}));

const base = {
  pointOfSale: 1,
  invoiceNumber: 1,
  currency: "ARS",
  expectedInvoiceId: null,
  invoiceLines: [],
  arcaLines: null,
  arcaFingerprint: null,
  buckets: [],
  ack: null,
  ackStale: false,
  otherTaxesImplied: false,
  arcaSumsToTotal: null,
};

const it1: ArcaTaxReconciliationItem = {
  ...base,
  invoiceId: 5,
  issueDate: "2026-12-02",
  emitterCuit: "30-12345678-9",
  emitterName: "Coca",
  invoiceType: 6,
  total: 10000,
  status: "completable",
  reason: "arca_available",
  arcaFingerprint: "fp-1",
  arcaSumsToTotal: true,
};

const it2: ArcaTaxReconciliationItem = {
  ...base,
  invoiceId: 6,
  issueDate: "2026-12-03",
  emitterCuit: "30-98765432-1",
  emitterName: "Juan",
  invoiceType: 6,
  total: 5000,
  status: "divergent",
  reason: "differs",
  arcaFingerprint: "fp-2",
  arcaSumsToTotal: true,
  buckets: [
    { key: "VAT:21", concept: "VAT", rate: 21, invoice: 1000, arca: 949.5, diff: 50.5, matches: false },
    { key: "NET_TAXED:21", concept: "NET_TAXED", rate: 21, invoice: 4000, arca: 4000, diff: 0, matches: true },
  ],
};

const it3: ArcaTaxReconciliationItem = {
  ...base,
  invoiceId: 7,
  issueDate: "2026-12-04",
  emitterCuit: "30-11111111-2",
  emitterName: "OK Co",
  invoiceType: 6,
  total: 800,
  status: "ok",
  reason: "matches_arca",
  arcaFingerprint: "fp-3",
  ack: { arcaFingerprint: "fp-3", note: "ajuste redondeo", createdAt: "2026-12-05T10:00:00Z" },
};

beforeEach(() => {
  vi.clearAllMocks();
  h.list.mockResolvedValue({
    success: true as never,
    period: "2026-12",
    counts: { completable: 1, manual: 0, ok: 2, divergent: 1 },
    items: [it1, it2, it3],
  });
  h.complete.mockResolvedValue({ success: true as never, applied: [5], skipped: [] });
  h.normalize.mockResolvedValue({ success: true as never, item: it2 });
  h.ack.mockResolvedValue({ success: true as never, item: it2 });
  h.unack.mockResolvedValue({ success: true as never, item: it2 });
});

describe("Reconciliation", () => {
  it("carga la lista con el período mes actual y muestra los items", async () => {
    renderWithProviders(<Reconciliation />);
    expect(await screen.findByText("Coca")).toBeInTheDocument();
    expect(screen.getByText("$ 10.000,00")).toBeInTheDocument();
    await waitFor(() =>
      expect(h.list).toHaveBeenCalledWith(expect.stringMatching(/^\d{4}-(0[1-9]|1[0-2])$/))
    );
  });

  it("muestra los conteos por estado", async () => {
    renderWithProviders(<Reconciliation />);
    expect(await screen.findByText("1 por completar")).toBeInTheDocument();
    expect(screen.getByText("1 divergente")).toBeInTheDocument();
    expect(screen.getByText("2 OK")).toBeInTheDocument();
  });

  it("recarga al cambiar el período", async () => {
    // The period options are built from today's date, so the clock is fixed
    // (docs/testing): 2026 stays one of the options whatever day the test runs.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 5, 15, 12));
    try {
      renderWithProviders(<Reconciliation />);
      await screen.findByText("Coca");
      fireEvent.change(screen.getByLabelText("Período"), { target: { value: "2026" } });
      await waitFor(() => expect(h.list).toHaveBeenCalledWith("2026"));
    } finally {
      vi.useRealTimers();
    }
  });

  it("completa en lote los comprobantes completables desde ARCA", async () => {
    renderWithProviders(<Reconciliation />);
    await screen.findByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Completar desde ARCA" }));
    await waitFor(() => expect(h.complete).toHaveBeenCalledWith([5]));
    await waitFor(() =>
      expect(h.toast).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Desglose completado" })
      )
    );
  });

  it("trocea la finalización en lotes de 500 cuando hay más de 500 comprobantes", async () => {
    const many = Array.from({ length: 501 }, (_, i) => ({
      ...base,
      invoiceId: 1000 + i,
      issueDate: "2026-12-02",
      emitterCuit: "30-12345678-9",
      emitterName: "Coca",
      invoiceType: 6,
      total: 100,
      status: "completable",
      reason: "arca_available",
      arcaFingerprint: `fp-${i}`,
      arcaSumsToTotal: true,
    }));
    h.list.mockResolvedValue({
      success: true as never,
      period: "2026-12",
      counts: { completable: 501, manual: 0, ok: 0, divergent: 0 },
      items: many,
    });
    h.complete.mockResolvedValue({ success: true as never, applied: [], skipped: [] });
    renderWithProviders(<Reconciliation />);
    await screen.findAllByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Completar desde ARCA" }));
    await waitFor(() => expect(h.complete).toHaveBeenCalledTimes(2));
    expect(h.complete.mock.calls[0][0]).toHaveLength(500);
    expect(h.complete.mock.calls[1][0]).toHaveLength(1);
  }, 20000);

  it("el detalle expandido muestra los buckets con la diferencia", async () => {
    renderWithProviders(<Reconciliation />);
    await screen.findByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle 6" }));
    expect(await screen.findByText("IVA 21%")).toBeInTheDocument();
    expect(screen.getByText("$ 50,50")).toBeInTheDocument();
  });

  it("reconoce la diferencia actual con nota", async () => {
    renderWithProviders(<Reconciliation />);
    await screen.findByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle 6" }));
    await screen.findByText("IVA 21%");
    fireEvent.change(screen.getByLabelText("Nota"), { target: { value: "diferencia de redondeo" } });
    fireEvent.click(screen.getByRole("button", { name: "Reconocer diferencia" }));
    await waitFor(() => expect(h.ack).toHaveBeenCalledWith(6, "fp-2", "diferencia de redondeo"));
  });

  it("quita el reconocimiento existente", async () => {
    renderWithProviders(<Reconciliation />);
    await screen.findByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle 7" }));
    await screen.findByText("ajuste redondeo");
    fireEvent.click(screen.getByRole("button", { name: "Quitar reconocimiento" }));
    await waitFor(() => expect(h.unack).toHaveBeenCalledWith(7));
  });

  it("normaliza con la huella vigente", async () => {
    renderWithProviders(<Reconciliation />);
    await screen.findByText("Coca");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle 6" }));
    await screen.findByText("IVA 21%");
    fireEvent.click(screen.getByRole("button", { name: "Normalizar" }));
    await waitFor(() => expect(h.normalize).toHaveBeenCalledWith(6, "fp-2"));
  });

  it("degrada cuando el servicio no está disponible", async () => {
    h.list.mockRejectedValue(new ArcaApiError("offline", 0, true));
    renderWithProviders(<Reconciliation />);
    expect(
      await screen.findByText("Servicio de documentos ARCA no disponible")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.list).toHaveBeenCalledTimes(2));
  });

  it("muestra el estado vacío", async () => {
    h.list.mockResolvedValue({
      success: true as never,
      period: "2026-12",
      counts: { completable: 0, manual: 0, ok: 0, divergent: 0 },
      items: [],
    });
    renderWithProviders(<Reconciliation />);
    expect(await screen.findByText(/Sin comprobantes en el período/i)).toBeInTheDocument();
  });
});
